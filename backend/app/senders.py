"""Match a message's sender to an account or parser by its `sender_match` pattern.

Rules (docs/data-model.md, accounts and parsers):
- Both sides are compared lowercased; "Name <addr>" counts as "addr".
- A pattern with "@" is an email address and must equal the sender's address.
- A pattern with a "." but no "@" is a domain: the sender's domain must equal it
  or end with "." plus it (so "bca.co.id" matches "info@klikbca.bca.co.id").
- Any other pattern is an SMS sender ID and must equal the sender.
When several patterns match, the most specific wins: address, then domain, then
SMS ID, and within one kind the longest pattern.
"""

import re
from collections.abc import Iterable

_ANGLE = re.compile(r"<([^<>]+)>")


def normalize_sender(sender: str) -> str:
    value = sender.strip().lower()
    found = _ANGLE.search(value)
    return found.group(1).strip() if found else value


def match_rank(sender: str | None, pattern: str | None) -> tuple[int, int] | None:
    """(kind, length) when the pattern matches, higher is more specific; else None."""
    if not sender or not pattern or not pattern.strip():
        return None
    address = normalize_sender(sender)
    pat = pattern.strip().lower()
    if "@" in pat:
        return (3, len(pat)) if address == pat else None
    if "." in pat:
        if "@" not in address:
            return None
        domain = address.rsplit("@", 1)[1]
        if domain == pat or domain.endswith("." + pat):
            return (2, len(pat))
        return None
    return (1, len(pat)) if address == pat else None


def best_match[T](sender: str | None, candidates: Iterable[tuple[T, str | None]]) -> T | None:
    """Return the item whose pattern matches the sender most specifically, or None."""
    best: T | None = None
    best_rank: tuple[int, int] | None = None
    for item, pattern in candidates:
        rank = match_rank(sender, pattern)
        if rank is not None and (best_rank is None or rank > best_rank):
            best, best_rank = item, rank
    return best
