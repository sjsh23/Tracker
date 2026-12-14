"""Masking tests from the docs/prd.md sample and fake test messages.

Step 6 adds the audit receipts from docs/receipts/. All names and numbers here are fake.
"""

import pytest

from app.masking import fail_closed_check, mask, parse_idr, unmask

NAMES = ["FAKE PERSON"]
NUMBERS = ["5550001111"]


def masked(text: str):
    return mask(text, NAMES, NUMBERS)


def test_prd_sample():
    result = masked(
        "Transfer Rp 250.000 ke SITI AMINAH rek 1234567890 berhasil. Saldo Rp 4.120.500"
    )
    assert result.masked_text == (
        "Transfer [AMOUNT_1] ke [NAME_1] rek [ACCOUNT_1] berhasil. Saldo [BALANCE_1]"
    )
    assert result.blocked is None
    assert result.mapping == {
        "[AMOUNT_1]": "Rp 250.000",
        "[NAME_1]": "SITI AMINAH",
        "[ACCOUNT_1]": "1234567890",
        "[BALANCE_1]": "Rp 4.120.500",
    }


def test_api_sample_with_reference():
    result = masked(
        "Pembayaran Rp 189.000 ke SHOPEE ID berhasil dari rek 1234567890. "
        "Saldo Rp 4.120.500. Ref 88812345"
    )
    assert result.masked_text == (
        "Pembayaran [AMOUNT_1] ke SHOPEE ID berhasil dari rek [ACCOUNT_1]. "
        "Saldo [BALANCE_1]. Ref [REF_1]"
    )
    assert result.blocked is None


@pytest.mark.parametrize("card", ["4111 1111 1111 1111", "4111-1111-1111-1111", "4111111111111111"])
def test_card_number_becomes_card_and_passes(card):
    result = masked(f"Kartu {card} dipakai di GRAB*FOOD Rp 68.000")
    assert result.masked_text == "Kartu [CARD_1] dipakai di GRAB*FOOD [AMOUNT_1]"
    assert result.blocked is None


@pytest.mark.parametrize("hidden", ["****1234", "xxxx 1234", "**** 1234"])
def test_partly_hidden_card(hidden):
    result = masked(f"Transaksi kartu {hidden} Rp 50.000")
    assert result.masked_text == "Transaksi kartu [CARD_1] [AMOUNT_1]"
    assert result.blocked is None


def test_all_caps_transfer_name_stops_at_digits():
    result = masked("TRANSFER KE BUDI SANTOSO 12345678 RP 50.000 BERHASIL")
    assert result.masked_text == "TRANSFER KE [NAME_1] [ACCOUNT_1] [AMOUNT_1] BERHASIL"
    assert result.mapping["[NAME_1]"] == "BUDI SANTOSO"
    assert result.mapping["[ACCOUNT_1]"] == "12345678"
    assert result.blocked is None


def test_name_is_at_most_four_words_and_stops_at_line_end():
    result = masked("Transfer ke ANDI BUDI CANDRA DEWI EKA\nRp 10.000")
    assert result.mapping["[NAME_1]"] == "ANDI BUDI CANDRA DEWI"
    result = masked("kepada Siti Aminah\nberhasil Rp 10.000")
    assert result.mapping["[NAME_1]"] == "Siti Aminah"


def test_merchant_after_payment_keyword_stays_readable():
    assert "SHOPEE ID" in masked("Pembayaran Rp 10.000 ke SHOPEE ID").masked_text


def test_phone_email_balance_formats():
    result = masked(
        "Hubungi 0812-3456-7890 atau cs@bank.example.com. Saldo akhir: IDR 1,250,000.00"
    )
    assert result.masked_text == "Hubungi [PHONE_1] atau [EMAIL_1]. Saldo akhir: [BALANCE_1]"
    assert masked("Telp +62 812 3456 7890").masked_text == "Telp [PHONE_1]"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Bayar Rp50.000", "Bayar [AMOUNT_1]"),
        ("Bayar Rp 50.000,00", "Bayar [AMOUNT_1]"),
        ("Bayar IDR 50,000.00", "Bayar [AMOUNT_1]"),
        ("Bayar IDR 50,000", "Bayar [AMOUNT_1]"),
        ("Total 1.250.000 lunas", "Total [AMOUNT_1] lunas"),
    ],
)
def test_amount_formats(text, expected):
    result = masked(text)
    assert result.masked_text == expected
    assert result.blocked is None


def test_same_value_same_placeholder():
    result = masked("Bayar Rp 10.000, diskon Rp 2.000, total Rp 10.000")
    assert result.masked_text == "Bayar [AMOUNT_1], diskon [AMOUNT_2], total [AMOUNT_1]"


def test_dates_and_times_stay_readable():
    text = "Rp 10.000 pada 12/12/2026 10.22 WIB, 2026-12-12 10:22:05, 12 Des 2026, Desember 2026"
    result = masked(text)
    assert result.masked_text == (
        "[AMOUNT_1] pada 12/12/2026 10.22 WIB, 2026-12-12 10:22:05, 12 Des 2026, Desember 2026"
    )
    assert result.blocked is None


def test_reference_codes_and_transaction_ids():
    result = masked("No. Ref: ABC123456 ID Transaksi 998877665")
    assert result.masked_text == "No. Ref: [REF_1] ID Transaksi [REF_2]"


def test_known_personal_values():
    result = masked("Halo fake person, rekening 555-000-1111 aktif")
    assert result.masked_text == "Halo [NAME_1], rekening [ACCOUNT_1] aktif"
    assert result.blocked is None


def test_unrecognized_digit_run_blocks():
    result = masked("Kode unik 987654 untuk transaksi")
    assert result.blocked == "digits"


def test_personal_value_that_survives_blocks():
    # Glued to another word, rule 1 does not see it as a whole name; the check still does.
    result = masked("Dari XFAKE PERSON Rp 10.000")
    assert result.blocked == "personal_value"


@pytest.mark.parametrize("text", ["Total 50,000 di toko", "Total 1.250", "Kode 12-34"])
def test_check_counts_digits_joined_by_separators(text):
    # The rules would mask these; the check alone must still catch them unmasked.
    assert fail_closed_check(text, [], []) == "digits"


def test_check_ignores_placeholders_and_short_numbers():
    assert fail_closed_check("[AMOUNT_12] ke [REF_3] jam 10", [], []) is None


def test_mapping_is_never_in_repr():
    result = masked("Transfer Rp 250.000 ke SITI AMINAH rek 1234567890")
    text = repr(result) + str(result)
    for secret in ("250.000", "SITI AMINAH", "1234567890"):
        assert secret not in text


def test_unmask():
    result = masked("Transfer Rp 250.000 ke SITI AMINAH")
    assert unmask("To [NAME_1]", result.mapping) == "To SITI AMINAH"
    with pytest.raises(KeyError):
        unmask("[NAME_9]", result.mapping)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Rp50.000", 50_000),
        ("Rp 50.000,00", 50_000),
        ("IDR 50,000.00", 50_000),
        ("IDR 50,000", 50_000),
        ("Rp1.250.000", 1_250_000),
        ("Rp 1.250.000,00", 1_250_000),
        ("50000,00", 50_000),
        ("Rp 10.000,50", 10_001),
        ("189000", 189_000),
    ],
)
def test_parse_idr(text, expected):
    assert parse_idr(text) == expected


@pytest.mark.parametrize("text", ["Rp", "abc", "1.2.3", "Rp 1,23,4"])
def test_parse_idr_rejects(text):
    with pytest.raises(ValueError):
        parse_idr(text)
