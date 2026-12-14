"""Check the LLM provider once, live: does it answer in the expected JSON shape?

Run from backend/:  uv run python -m scripts.check_llm

Uses LLM_BASE_URL, LLM_API_KEY, LLM_MODEL and LLM_JSON_MODE from .env. Sends one
fixed, fake, already masked message: only placeholders and a made-up shop, so no
personal data leaves the machine. Prints the drafts it got back and ends with OK.
If the provider rejects response_format, set LLM_JSON_MODE=off and run it again.
"""

import sys
import time
from datetime import datetime

from app.config import get_settings
from app.llm import LlmUnavailable, OpenAICompatibleProvider, to_drafts
from app.timeutil import WIB

MASKED = (
    "Notifikasi Transaksi\n\n"
    "Pembayaran [AMOUNT_1] ke TOKO CONTOH berhasil dari rek [ACCOUNT_1] "
    "pada 12/12/2026 10:22 WIB. Saldo [BALANCE_1]. Ref [REF_1]"
)
FAKE_MAP = {
    "[AMOUNT_1]": "Rp 189.000",
    "[ACCOUNT_1]": "0000000000",
    "[BALANCE_1]": "Rp 1.000.000",
    "[REF_1]": "REF0000",
}
RECEIVED = datetime(2026, 12, 12, 10, 22, 30, tzinfo=WIB)


def main() -> int:
    settings = get_settings()
    if not (settings.llm_base_url and settings.llm_api_key and settings.llm_model):
        print("LLM_BASE_URL, LLM_API_KEY and LLM_MODEL must all be set in .env")
        return 1
    provider = OpenAICompatibleProvider(
        settings.llm_base_url,
        settings.llm_api_key.get_secret_value(),
        settings.llm_model,
        settings.llm_json_mode,
    )
    print(f"provider: {provider.provider}, model: {provider.model}")
    print(f"json mode: {settings.llm_json_mode}")
    started = time.monotonic()
    try:
        output = provider.complete(MASKED)
        drafts = to_drafts(output, FAKE_MAP, RECEIVED)
    except LlmUnavailable as exc:
        print(f"FAILED after {time.monotonic() - started:.1f} s: {exc.reason}")
        if exc.response_json is not None:
            print(f"model answered: {exc.response_json}")
        return 1
    print(f"answered in {time.monotonic() - started:.1f} s (timeout is 8 s)")
    for draft in drafts:
        print(
            f"draft: {draft.amount_idr} {draft.direction} {draft.merchant!r} "
            f"{draft.occurred_at.isoformat()}"
        )
    ok = len(drafts) == 1 and drafts[0].amount_idr == 189_000 and drafts[0].direction == "debit"
    print("OK" if ok else "UNEXPECTED: expected one debit of 189000")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
