"""Masking: replace every sensitive value with a typed placeholder before any LLM call.

Privacy rules (CLAUDE.md, docs/prd.md "Masking design"):
- Names, account and card numbers, phone numbers, emails, reference IDs,
  balances and amounts become placeholders such as [AMOUNT_1].
- The placeholder map lives in memory for one request only. It is never
  stored, logged or printed (it is left out of repr).
- Fail closed: if a run of 4 or more digits, or a known personal value, is still
  in the masked text, the result is `blocked` and nothing may be sent.

Rules run in this order; each one sees the text the previous ones produced:
1. known personal values from MASK_NAMES and MASK_NUMBERS;
2. emails and phone numbers;
3. card numbers, plain, grouped or already partly hidden (****1234);
4. a number after Saldo or Balance becomes a balance;
5. a code after a reference keyword becomes a reference, a number after an
   account keyword becomes an account;
6. a number after Rp or IDR, or any number with thousands separators, becomes
   an amount;
7. a name after a transfer keyword (at most 4 words), plus a number right
   after that name (the recipient's account).
Dates and clock times stay readable (the LLM needs them) and are set aside
during the fail-closed check.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

# ---------------------------------------------------------------------------
# Patterns
# ---------------------------------------------------------------------------

_MONTHS = (
    "januari|january|jan|februari|february|feb|maret|march|mar|april|apr|mei|may|"
    "juni|june|jun|juli|july|jul|agustus|august|agu|agt|aug|september|sept|sep|"
    "oktober|october|okt|oct|november|nov|desember|december|des|dec"
)
_DAY = r"(?:0?[1-9]|[12]\d|3[01])"
_MONTH_NUM = r"(?:0?[1-9]|1[0-2])"
_YEAR = r"(?:19|20)\d{2}"

_DATE = re.compile(
    rf"(?<![\d.,-])(?:"
    rf"{_YEAR}-{_MONTH_NUM}-{_DAY}"  # 2026-12-12
    rf"|{_DAY}[/-]{_MONTH_NUM}[/-](?:{_YEAR}|\d{{2}})"  # 12/12/2026, 12-12-26
    rf"|{_DAY}\s+(?:{_MONTHS})\.?\s+{_YEAR}"  # 12 Des 2026
    rf"|(?:{_MONTHS})\.?\s+{_YEAR}"  # Desember 2026
    rf")(?![\d.,-]*\d)",
    re.IGNORECASE,
)
_TIME = re.compile(r"(?<![\d.,])(?:[01]?\d|2[0-3])[:.][0-5]\d(?:[:.][0-5]\d)?(?![\d.,]*\d)")

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"(?<![\w+])(?:\+62[\s-]?|62|0)8\d(?:[\s-]?\d){7,11}(?!\d)")

_CARD_GROUPED = re.compile(r"(?<![\d-])\d{4}(?:[ -]\d{4}){2,3}(?:[ -]\d{1,3})?(?![\d-])")
_CARD_PLAIN = re.compile(r"(?<!\d)\d{13,19}(?!\d)")
_CARD_HIDDEN = re.compile(r"(?<![\w*])[*xX•]{2,}[ -]?\d{4}(?!\d)")

_NUMBER = r"\d(?:[\d.,]*\d)?"
_BALANCE = re.compile(
    rf"\b(?:saldo|balance)(?:\s+(?:akhir|tersedia|available|anda|your))?\s*:?\s*"
    rf"(?P<value>(?:(?:Rp|IDR)\.?\s*)?{_NUMBER})",
    re.IGNORECASE,
)
_REF = re.compile(
    r"\b(?:no\.?\s*ref(?:erensi)?|ref(?:erence|erensi)?|id\s*transaksi|no\.?\s*transaksi)"
    r"\.?\s*[:#]?\s*(?P<value>(?=[A-Z0-9-]*\d)[A-Z0-9][A-Z0-9-]{3,})",
    re.IGNORECASE,
)
_ACCOUNT = re.compile(
    r"\b(?:no\.?\s*rek(?:ening)?|rekening|rek|account(?:\s*no)?|acc(?:\s*no)?)\b"
    r"\.?\s*[:#]?\s*(?P<value>\d(?:[\d.-]*\d)?)",
    re.IGNORECASE,
)
_AMOUNT_CURRENCY = re.compile(rf"\b(?:Rp|IDR)\.?\s*{_NUMBER}", re.IGNORECASE)
_AMOUNT_BARE = re.compile(r"(?<![\d.,])\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{2})?(?![\d.,]*\d)")

_NAME_KEYWORD = re.compile(
    r"\b(?:transfer(?:\s+\[AMOUNT_\d+\])?\s+(?:ke|dari)|kepada|a\.n\.?|atas\s+nama"
    r"|penerima\s*:|pengirim\s*:)[ \t]*",
    re.IGNORECASE,
)
_NAME_WORD = re.compile(r"[A-Za-z][A-Za-z']*")
# Words that end a name even in an all-caps receipt.
_NAME_STOP = {
    "rek", "rekening", "no", "ref", "sebesar", "senilai", "sejumlah", "nominal",
    "berhasil", "via", "dari", "ke", "pada", "tanggal", "tgl", "bank", "di", "dengan",
    "untuk", "telah", "sudah", "rp", "idr",
}  # fmt: skip
_RECIPIENT_NUMBER = re.compile(r"[ \t]*(?P<value>\d(?:[\d.-]*\d)?)")

_PLACEHOLDER = re.compile(r"\[[A-Z]+_\d+\]")
# Fail-closed (a): 4 or more digits, where digits joined by ".", "," or "-" count as one run.
_DIGIT_RUN = re.compile(r"\d(?:[.,-]?\d){3,}")
_SEPARATED_DIGITS = re.compile(r"\d(?:[\s.,-]*\d)*")

# Set-aside markers for dates and times: private-use characters, no digits.
_HOLD_OPEN, _HOLD_CLOSE = "", ""
_HOLD = re.compile(f"{_HOLD_OPEN}([a-z]+){_HOLD_CLOSE}")


# ---------------------------------------------------------------------------
# Result
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MaskResult:
    masked_text: str
    # Placeholder -> real value. In memory for this request only: never store or log it.
    mapping: dict[str, str] = field(repr=False)
    # None when the text may be sent; "digits" or "personal_value" when blocked.
    blocked: str | None = None

    @property
    def placeholder_count(self) -> int:
        return len(self.mapping)


class _Placeholders:
    def __init__(self) -> None:
        self.mapping: dict[str, str] = {}
        self._by_key: dict[tuple[str, str], str] = {}
        self._counts: dict[str, int] = {}

    def get(self, kind: str, value: str) -> str:
        """The same value of the same kind always gets the same placeholder."""
        key = (kind, _normal(kind, value))
        if key not in self._by_key:
            self._counts[kind] = self._counts.get(kind, 0) + 1
            placeholder = f"[{kind}_{self._counts[kind]}]"
            self._by_key[key] = placeholder
            self.mapping[placeholder] = value
        return self._by_key[key]


def _normal(kind: str, value: str) -> str:
    if kind in {"CARD", "ACCOUNT", "PHONE"}:
        return re.sub(r"\D", "", value)
    return " ".join(value.casefold().split())


def _alpha(index: int) -> str:
    letters = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        letters = chr(ord("a") + rest) + letters
    return letters


# ---------------------------------------------------------------------------
# Masking
# ---------------------------------------------------------------------------


def mask(text: str, names: Iterable[str] = (), numbers: Iterable[str] = ()) -> MaskResult:
    """Mask `text`. `names` and `numbers` are the private MASK_NAMES and MASK_NUMBERS."""
    names = [n.strip() for n in names if n and n.strip()]
    numbers = [re.sub(r"\D", "", n) for n in numbers if n and re.sub(r"\D", "", n)]
    ph = _Placeholders()
    held: list[str] = []

    def hold(match: re.Match[str]) -> str:
        held.append(match.group(0))
        return f"{_HOLD_OPEN}{_alpha(len(held) - 1)}{_HOLD_CLOSE}"

    def whole(kind: str):
        return lambda m: ph.get(kind, m.group(0))

    def group(kind: str):
        def repl(m: re.Match[str]) -> str:
            prefix = m.group(0)[: m.start("value") - m.start()]
            return prefix + ph.get(kind, m.group("value"))

        return repl

    # 1. Known personal values first, so no later rule can split them.
    for number in sorted(set(numbers), key=len, reverse=True):
        pattern = re.compile(r"(?<!\d)" + r"[\s.-]?".join(number) + r"(?!\d)")
        kind = "CARD" if 13 <= len(number) <= 19 else "ACCOUNT"
        text = pattern.sub(whole(kind), text)
    for name in sorted(set(names), key=len, reverse=True):
        words = [re.escape(w) for w in name.split()]
        pattern = re.compile(r"\b" + r"\s+".join(words) + r"\b", re.IGNORECASE)
        text = pattern.sub(whole("NAME"), text)

    # Dates stay readable: set them aside so no rule below touches them.
    text = _DATE.sub(hold, text)

    # 2. Emails and phone numbers.
    text = _EMAIL.sub(whole("EMAIL"), text)
    text = _PHONE.sub(whole("PHONE"), text)

    # 3. Card numbers.
    text = _CARD_HIDDEN.sub(whole("CARD"), text)
    text = _CARD_GROUPED.sub(whole("CARD"), text)
    text = _CARD_PLAIN.sub(whole("CARD"), text)

    # 4. Balances.
    text = _BALANCE.sub(group("BALANCE"), text)

    # 5. References and account numbers after a keyword.
    text = _REF.sub(group("REF"), text)
    text = _ACCOUNT.sub(group("ACCOUNT"), text)

    # 6. Amounts.
    text = _AMOUNT_CURRENCY.sub(whole("AMOUNT"), text)
    text = _AMOUNT_BARE.sub(whole("AMOUNT"), text)

    # 7. Names after a transfer keyword, and the recipient's number right after.
    text = _mask_transfer_names(text, ph)

    # Clock times stay readable too ("10.22 WIB" would otherwise look like 4 digits).
    text = _TIME.sub(hold, text)

    blocked = fail_closed_check(text, names, numbers)
    masked = _HOLD.sub(lambda m: held[_index(m.group(1))], text)
    return MaskResult(masked_text=masked, mapping=ph.mapping, blocked=blocked)


def _index(letters: str) -> int:
    value = 0
    for char in letters:
        value = value * 26 + (ord(char) - ord("a") + 1)
    return value - 1


def _mask_transfer_names(text: str, ph: _Placeholders) -> str:
    out: list[str] = []
    pos = 0
    for keyword in _NAME_KEYWORD.finditer(text):
        if keyword.start() < pos:
            continue
        cursor = keyword.end()
        words: list[tuple[int, int]] = []
        while len(words) < 4:
            word = _NAME_WORD.match(text, cursor)
            if not word:
                break
            token = word.group(0)
            if token.casefold() in _NAME_STOP or token.islower():
                break
            # A word glued to a digit or bracket is not part of a name.
            after = text[word.end() : word.end() + 1]
            if after and (after.isdigit() or after == "["):
                break
            words.append(word.span())
            gap = re.match(r"[ \t]+", text[word.end() :])
            if not gap:
                cursor = word.end()
                break
            cursor = word.end() + gap.end()
        if not words:
            continue
        name_start, name_end = words[0][0], words[-1][1]
        out.append(text[pos:name_start])
        out.append(ph.get("NAME", text[name_start:name_end]))
        pos = name_end
        recipient = _RECIPIENT_NUMBER.match(text, pos)
        if recipient and len(re.sub(r"\D", "", recipient.group("value"))) >= 4:
            out.append(text[pos : recipient.start("value")])
            out.append(ph.get("ACCOUNT", recipient.group("value")))
            pos = recipient.end("value")
    out.append(text[pos:])
    return "".join(out)


def fail_closed_check(text: str, names: list[str], numbers: list[str]) -> str | None:
    """Return why the masked text must not be sent, or None if it may be."""
    visible = _PLACEHOLDER.sub(" ", text)  # held dates and times contain no digits
    if _DIGIT_RUN.search(visible):
        return "digits"
    folded = " ".join(visible.casefold().split())
    for name in names:
        if " ".join(name.casefold().split()) in folded:
            return "personal_value"
    runs = [re.sub(r"\D", "", run) for run in _SEPARATED_DIGITS.findall(visible)]
    for number in numbers:
        if any(number in run for run in runs):
            return "personal_value"
    return None


def unmask(value: str, mapping: dict[str, str]) -> str:
    """Swap placeholders in `value` back to their real values. Unknown ones raise KeyError."""
    return _PLACEHOLDER.sub(lambda m: mapping[m.group(0)], value)


# ---------------------------------------------------------------------------
# Amounts
# ---------------------------------------------------------------------------


def parse_idr(text: str) -> int:
    """Parse an amount such as "Rp 1.250.000,00" or "IDR 50,000.00" into whole rupiah.

    - If both "." and "," appear, the last one is the decimal mark.
    - A separator followed by exactly 3 digits is a thousands separator.
    - Otherwise a single separator is the decimal mark ("50000,00").
    Raises ValueError for anything else.
    """
    value = re.sub(r"(?i)rp|idr|\s", "", text).strip(".")
    if not re.fullmatch(r"\d[\d.,]*", value):
        raise ValueError("not an amount")
    if "." in value and "," in value:
        decimal_mark = "." if value.rfind(".") > value.rfind(",") else ","
        thousands = "," if decimal_mark == "." else "."
        whole, frac = value.rsplit(decimal_mark, 1)
        whole = whole.replace(thousands, "")
    elif "." in value or "," in value:
        sep = "." if "." in value else ","
        parts = value.split(sep)
        if all(len(part) == 3 for part in parts[1:]):
            whole, frac = "".join(parts), "0"
        elif len(parts) == 2:
            whole, frac = parts
        else:
            raise ValueError("not an amount")
    else:
        whole, frac = value, "0"
    if not whole.isdigit() or not (frac or "0").isdigit():
        raise ValueError("not an amount")
    try:
        amount = Decimal(f"{whole}.{frac or '0'}")
    except InvalidOperation as exc:
        raise ValueError("not an amount") from exc
    return int(amount.quantize(Decimal(1), rounding=ROUND_HALF_UP))
