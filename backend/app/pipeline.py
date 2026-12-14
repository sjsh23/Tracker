"""The ingest pipeline: save, claim, parse (regex or masked LLM), and the retry sweeper.

Everything runs inside the request: on Vercel nothing may run after the response
(docs/api.md section 4). The raw message is committed before any parsing, and no
transaction stays open during the Groq call.
"""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from psycopg.pq import TransactionStatus

from app import repo
from app.config import get_settings
from app.llm import GROQ_TIMEOUT_S, DraftProvider, LlmUnavailable, to_drafts
from app.masking import mask
from app.parsers import PARSERS, Message, ParsedTransaction
from app.senders import best_match

logger = logging.getLogger(__name__)

Clock = Callable[[], float]

# The sweep claims a row only if a full Groq call plus this margin still fits.
SWEEP_MARGIN_S = 2


@dataclass
class Outcome:
    raw_message_id: UUID
    status: str
    replay: bool = False
    transactions: list[dict[str, Any]] = field(default_factory=list)


class _AlreadyFinished(Exception):
    """Another worker finished this message first; drop our result."""


def ingest_message(
    conn: repo.Conn,
    *,
    source: str,
    sender: str | None,
    subject: str | None,
    body: str,
    received_at: Any,
    provider: DraftProvider | None,
) -> Outcome:
    """Replay check, save, claim, then parse the new message."""
    with conn.transaction():
        previous = repo.find_replay(conn, sender, body)
        if previous is None:
            parser = best_match(sender, ((p, p["sender_match"]) for p in repo.active_parsers(conn)))
            raw = repo.insert_raw_message(
                conn,
                source=source,
                sender=sender,
                subject=subject,
                body=body,
                received_at=received_at,
                parser_id=parser["id"] if parser else None,
            )
            claimed = repo.claim_raw_message(conn, raw["id"])
    # Committed: the message is safe before any parsing happens.
    if previous is not None:
        return Outcome(
            raw_message_id=previous["id"],
            status=previous["parse_status"],
            replay=True,
            transactions=repo.transactions_for_message(conn, previous["id"]),
        )
    status = process_claimed(conn, claimed, provider) if claimed else raw["parse_status"]
    return Outcome(
        raw_message_id=raw["id"],
        status=status,
        transactions=repo.transactions_for_message(conn, raw["id"]),
    )


def process_claimed(conn: repo.Conn, row: dict[str, Any], provider: DraftProvider | None) -> str:
    """Parse one claimed message and return its status afterwards."""
    raw_id = row["id"]
    accounts = repo.accounts_with_sender(conn)
    account = best_match(row["sender"], ((a, a["sender_match"]) for a in accounts))

    # 1. Sender parser, if one is registered for this sender.
    parsed: list[ParsedTransaction] = []
    if row["parser_id"]:
        name = repo.parser_name(conn, row["parser_id"])
        parse = PARSERS.get(name) if name else None
        if parse:
            message = Message(row["sender"], row["subject"], row["body"], row["received_at"])
            parsed = parse(message)
    if parsed:
        if account is None:
            return _finish(conn, raw_id, "failed")
        return _save_parsed(conn, row, account["id"], parsed)

    # 2. LLM step. Cheap reasons to stop come first, so nothing is sent needlessly.
    if account is None or provider is None:
        return _finish(conn, raw_id, "failed")
    settings = get_settings()
    text = f"{row['subject']}\n\n{row['body']}" if row["subject"] else row["body"]
    masked = mask(text, settings.mask_names, settings.mask_numbers)

    def log(response_json: dict[str, Any] | None, mask_check: str = "passed") -> None:
        repo.insert_llm_request(
            conn,
            raw_id=raw_id,
            provider=provider.provider,
            model=provider.model,
            masked_text=masked.masked_text,
            response_json=response_json,
            mask_check=mask_check,
        )

    if masked.blocked:
        logger.info("Masking blocked message %s (%s)", raw_id, masked.blocked)
        return _finish(conn, raw_id, "failed", lambda: log(None, "blocked"))

    try:
        output = provider.complete(masked.masked_text)
        drafts = to_drafts(output, masked.mapping, row["received_at"])
    except LlmUnavailable as exc:
        # Leave it pending: its attempt is used, the sweeper retries after 10 minutes.
        logger.warning("LLM unavailable for message %s (%s)", raw_id, exc.reason)
        with conn.transaction():
            log(exc.response_json)
        return "pending"

    if not drafts:
        return _finish(conn, raw_id, "failed", lambda: log(output))

    def save_drafts() -> None:
        log(output)
        for draft in drafts:
            repo.insert_transaction(
                conn,
                raw_id=raw_id,
                account_id=account["id"],
                category_id=repo.category_for_merchant(conn, draft.merchant),
                amount_idr=draft.amount_idr,
                direction=draft.direction,
                merchant=draft.merchant,
                occurred_at=draft.occurred_at,
                status="review",
                source="llm",
            )

    return _finish(conn, raw_id, "llm", save_drafts)


def _save_parsed(
    conn: repo.Conn, row: dict[str, Any], account_id: UUID, parsed: list[ParsedTransaction]
) -> str:
    dup_flags = [
        repo.find_duplicate(
            conn,
            raw_id=row["id"],
            amount_idr=tx.amount_idr,
            occurred_at=tx.occurred_at,
            account_id=account_id,
            sender=row["sender"],
            body=row["body"],
        )
        is not None
        for tx in parsed
    ]

    def save() -> None:
        for tx, is_dup in zip(parsed, dup_flags, strict=True):
            repo.insert_transaction(
                conn,
                raw_id=row["id"],
                account_id=account_id,
                category_id=repo.category_for_merchant(conn, tx.merchant),
                amount_idr=tx.amount_idr,
                direction=tx.direction,
                merchant=tx.merchant,
                occurred_at=tx.occurred_at,
                status="review" if is_dup else "confirmed",
                source="regex",
            )

    return _finish(conn, row["id"], "review" if any(dup_flags) else "parsed", save)


def _finish(
    conn: repo.Conn, raw_id: UUID, status: str, writes: Callable[[], None] | None = None
) -> str:
    """Set the final status and do the writes in one transaction, unless another
    worker finished the message first (then nothing is written)."""
    try:
        with conn.transaction():
            if not repo.set_status_if_pending(conn, raw_id, status):
                raise _AlreadyFinished
            if writes:
                writes()
    except _AlreadyFinished:
        return repo.get_status(conn, raw_id)
    return status


def sweep_stale(
    conn: repo.Conn,
    *,
    max_rows: int,
    deadline: float,
    provider: DraftProvider | None,
    clock: Clock = time.monotonic,
) -> int:
    """Retry stale pending messages, one at a time, and return how many were processed.

    A row is claimed only while the row cap allows and a full Groq call plus a
    margin still fits before the deadline: a claim uses up one of the 3 attempts,
    so never claim what there is no time to finish. Errors are logged by type
    and never fail the caller.
    """
    processed = 0
    for _ in range(max_rows):
        if deadline - clock() < GROQ_TIMEOUT_S + SWEEP_MARGIN_S:
            break
        try:
            row = repo.claim_one_stale(conn)
            if row is None:
                break
            process_claimed(conn, row, provider)
            processed += 1
        except Exception as exc:  # a sweep must never fail the request that runs it
            logger.warning("Sweep error: %s", type(exc).__name__)
            if conn.info.transaction_status != TransactionStatus.IDLE:
                conn.rollback()
    return processed
