"""Sender parsers: one module per sender, registered in PARSERS by name.

A `parsers` row (sender_match, name) points a sender at one of these functions.
A parser returns the transactions it found, or an empty list when the message
does not match, in which case the message goes to the LLM step. Parsers come in
step 6, built from the audit receipts in docs/receipts/; the registry is empty
until then.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Message:
    sender: str | None
    subject: str | None
    body: str
    received_at: datetime


@dataclass(frozen=True)
class ParsedTransaction:
    amount_idr: int
    direction: str  # "debit" or "credit"
    merchant: str | None
    occurred_at: datetime


Parser = Callable[[Message], list[ParsedTransaction]]

PARSERS: dict[str, Parser] = {}
