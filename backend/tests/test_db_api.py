"""The P0 app endpoints against a real Postgres (docs/api.md sections 5 to 10).

Needs TEST_DATABASE_URL (a throwaway database: tables are emptied). Login is
switched off here (require_owner is overridden); tests/test_auth.py covers it.
"""

import os
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any

import psycopg
import pytest
from psycopg.rows import dict_row

from app.auth import require_owner
from app.db import get_conn
from app.llm import get_provider
from app.timeutil import WIB, current_month, now_wib

TEST_DB = os.environ.get("TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.db,
    pytest.mark.skipif(not TEST_DB, reason="TEST_DATABASE_URL not set"),
]

OWNER = "00000000-0000-0000-0000-000000000000"
DRAFT = {"transactions": [{"amount": "[AMOUNT_1]", "direction": "debit", "merchant": "TOKO"}]}


class FakeProvider:
    provider = "cloudflare"
    model = "fake-model"

    def complete(self, masked_text: str) -> dict[str, Any]:
        return DRAFT


@pytest.fixture
def db():
    with psycopg.connect(
        TEST_DB, row_factory=dict_row, autocommit=True, prepare_threshold=None
    ) as conn:
        conn.execute(
            "truncate public.transactions, public.llm_requests, public.raw_messages, "
            "public.parsers, public.merchant_rules, public.budgets, public.accounts, "
            "public.categories cascade"
        )
        ids = SimpleNamespace(conn=conn)
        for name, kind, match in [
            ("BCA", "bank", "bca.example.com"),
            ("GoPay", "ewallet", None),
            ("Cash", "cash", None),
        ]:
            row = conn.execute(
                "insert into public.accounts (user_id, name, type, sender_match) "
                "values (%s, %s, %s, %s) returning id",
                (OWNER, name, kind, match),
            ).fetchone()
            setattr(ids, name.lower(), row["id"])
        for attr, name in [("food", "Food & drinks"), ("shop", "Shopping"), ("fees", "Fees")]:
            row = conn.execute(
                "insert into public.categories (user_id, name) values (%s, %s) returning id",
                (OWNER, name),
            ).fetchone()
            setattr(ids, attr, row["id"])
        conn.execute(
            "insert into public.merchant_rules (user_id, category_id, pattern, created_from) "
            "values (%s, %s, 'kopi', 'manual')",
            (OWNER, ids.food),
        )
        yield ids


@pytest.fixture
def api(client, db):
    def test_conn():
        yield db.conn

    client.app.dependency_overrides[get_conn] = test_conn
    client.app.dependency_overrides[require_owner] = lambda: None
    client.app.dependency_overrides[get_provider] = lambda: FakeProvider()
    return client


def tx(db, amount, *, account=None, category=None, direction="debit", merchant=None,
       at=None, status="confirmed", source="manual", note=None, raw=None) -> Any:  # fmt: skip
    row = db.conn.execute(
        "insert into public.transactions (user_id, account_id, category_id, amount_idr, "
        "direction, merchant, occurred_at, status, source, note, raw_message_id) "
        "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning id",
        (OWNER, account or db.bca, category, amount, direction, merchant,
         at or now_wib(), status, source, note, raw),
    ).fetchone()  # fmt: skip
    return row["id"]


def raw(db, status, *, sender="info@bca.example.com", body="Bayar", received=None,
        attempts=1, source="email") -> Any:  # fmt: skip
    row = db.conn.execute(
        "insert into public.raw_messages (user_id, source, sender, body, received_at, "
        "parse_status, parse_attempts) values (%s, %s, %s, %s, %s, %s, %s) returning id",
        (OWNER, source, sender, body, received or now_wib(), status, attempts),
    ).fetchone()
    return row["id"]


def llm_log(db, raw_id, mask_check="passed", text="Bayar [AMOUNT_1] [ACCOUNT_1] [AMOUNT_1]"):
    db.conn.execute(
        "insert into public.llm_requests (user_id, raw_message_id, provider, model, "
        "masked_text, response_json, mask_check) values (%s, %s, 'cloudflare', 'm', %s, "
        "null, %s)",
        (OWNER, raw_id, text, mask_check),
    )


def link_transfer(db, debit_id, credit_id):
    db.conn.execute(
        "update public.transactions set is_transfer = true, transfer_peer_id = %s where id = %s",
        (credit_id, debit_id),
    )
    db.conn.execute(
        "update public.transactions set is_transfer = true, transfer_peer_id = %s where id = %s",
        (debit_id, credit_id),
    )


def fee(db, debit_id, amount):
    row = db.conn.execute(
        "insert into public.transactions (user_id, account_id, category_id, amount_idr, "
        "direction, merchant, occurred_at, source, transfer_fee_for_id) "
        "select user_id, account_id, %s, %s, 'debit', 'Transfer fee', occurred_at, 'manual', id "
        "from public.transactions where id = %s returning id",
        (db.fees, amount, debit_id),
    ).fetchone()
    return row["id"]


# --- setup --------------------------------------------------------------------


def test_accounts_categories_and_suggest(api, db):
    accounts = api.get("/accounts").json()["items"]
    assert [a["name"] for a in accounts] == ["BCA", "GoPay", "Cash"]
    assert accounts[0]["sender_match"] == "bca.example.com"
    categories = api.get("/categories").json()["items"]
    assert [c["name"] for c in categories] == ["Food & drinks", "Shopping", "Fees"]
    found = api.get("/categories/suggest", params={"merchant": "Kopi Kenangan"}).json()
    assert found["rule"]["pattern"] == "kopi"
    assert found["category"] == {"id": str(db.food), "name": "Food & drinks"}
    none = api.get("/categories/suggest", params={"merchant": "Toko Buku"}).json()
    assert none["rule"] is None and none["category"] is None


# --- transactions -----------------------------------------------------------


def test_list_filters_search_and_drafts(api, db):
    tx(db, 68000, account=db.gopay, category=db.food, merchant="GrabFood", source="regex")
    tx(db, 28000, account=db.cash, merchant="Kopi Kenangan", note="with Budi")
    tx(db, 99000, category=db.shop, merchant="Tokopedia", source="llm")
    tx(db, 5000, merchant="Draft only", status="review")
    tx(db, 7000, merchant="Last month", at=now_wib() - timedelta(days=40))

    def merchants(**params):
        items = api.get("/transactions", params=params).json()["items"]
        return {i["merchant"] for i in items}

    assert merchants() == {"GrabFood", "Kopi Kenangan", "Tokopedia"}
    assert merchants(account_id=str(db.gopay)) == {"GrabFood"}
    assert merchants(category_id=str(db.shop)) == {"Tokopedia"}
    assert merchants(q="grab") == {"GrabFood"}  # merchant
    assert merchants(q="BUDI") == {"Kopi Kenangan"}  # note
    assert merchants(q="food &") == {"GrabFood"}  # category name
    assert merchants(q="cash") == {"Kopi Kenangan"}  # account name
    assert merchants(q="auto") == {"GrabFood"}  # source label
    assert merchants(q="llm") == {"Tokopedia"}
    assert merchants(q="manual") == {"Kopi Kenangan"}
    assert merchants(q="%") == set()  # wildcards are literal
    item = api.get("/transactions", params={"q": "grab"}).json()["items"][0]
    assert item["kind"] == "transaction"
    assert item["account"] == {"id": str(db.gopay), "name": "GoPay", "type": "ewallet"}
    assert item["category"]["name"] == "Food & drinks"
    assert item["occurred_at"].endswith("+07:00")


def test_pages_and_day_totals_span_pages(api, db):
    base = datetime.combine(current_month(), datetime.min.time(), WIB) + timedelta(hours=9)
    for minute in range(5):
        tx(db, 1000 * (minute + 1), merchant=f"m{minute}", at=base + timedelta(minutes=minute))
    seen, cursor, pages = [], None, 0
    while True:
        params = {"limit": 2, **({"cursor": cursor} if cursor else {})}
        data = api.get("/transactions", params=params).json()
        pages += 1
        seen += [i["merchant"] for i in data["items"]]
        assert data["day_totals"] == [
            {"date": base.date().isoformat(), "spent_idr": 15000, "income_idr": 0}
        ]
        cursor = data["next_cursor"]
        if cursor is None:
            break
    assert pages == 3
    assert seen == ["m4", "m3", "m2", "m1", "m0"]
    assert api.get("/transactions", params={"cursor": "not-a-cursor"}).status_code == 400
    assert api.get("/transactions", params={"month": "2026-13"}).status_code == 422


def test_transfer_pair_is_one_item(api, db):
    at = now_wib() - timedelta(minutes=5)
    debit = tx(db, 202500, account=db.bca, at=at)
    credit = tx(db, 200000, account=db.gopay, direction="credit", at=at)
    link_transfer(db, debit, credit)
    fee_id = fee(db, debit, 2500)
    items = api.get("/transactions").json()["items"]
    kinds = sorted((i["kind"], i.get("merchant")) for i in items)
    assert kinds == [("transaction", "Transfer fee"), ("transfer", None)]
    pair = next(i for i in items if i["kind"] == "transfer")
    assert pair["debit_id"] == str(debit) and pair["credit_id"] == str(credit)
    assert pair["from_account"]["name"] == "BCA" and pair["to_account"]["name"] == "GoPay"
    assert pair["amount_idr"] == 200000 and pair["fee_idr"] == 2500
    # Either side's account matches; only the fee counts as spending.
    gopay = api.get("/transactions", params={"account_id": str(db.gopay)}).json()
    assert [i["kind"] for i in gopay["items"]] == ["transfer"]
    totals = api.get("/transactions").json()["day_totals"]
    assert totals[0]["spent_idr"] == 2500 and totals[0]["income_idr"] == 0

    detail = api.get(f"/transactions/{debit}").json()
    assert detail["transfer_peer"]["id"] == str(credit)
    assert detail["fee"]["id"] == str(fee_id)

    # Deleting one side undoes the transfer first.
    assert api.delete(f"/transactions/{debit}").status_code == 204
    peer = api.get(f"/transactions/{credit}").json()
    assert peer["is_transfer"] is False and peer["transfer_peer_id"] is None
    assert api.get(f"/transactions/{fee_id}").status_code == 404


def test_get_hides_drafts(api, db):
    draft = tx(db, 5000, status="review")
    assert api.get(f"/transactions/{draft}").status_code == 404
    assert api.delete(f"/transactions/{draft}").status_code == 404


def test_create_with_rule_and_rule_applied(api, db):
    body = {
        "amount_idr": 45000,
        "direction": "debit",
        "account_id": str(db.cash),
        "merchant": "  Sate Pak Kumis ",
        "category_id": str(db.food),
        "occurred_at": "2026-12-12T08:05:00+07:00",
        "save_rule": True,
    }
    created = api.post("/transactions", json=body)
    assert created.status_code == 201
    data = created.json()
    assert data["transaction"]["merchant"] == "Sate Pak Kumis"
    assert data["transaction"]["source"] == "manual"
    assert data["transaction"]["status"] == "confirmed"
    assert data["rule_saved"]["pattern"] == "sate pak kumis"
    assert data["rule_saved"]["category"]["name"] == "Food & drinks"

    no_category = {"amount_idr": 28000, "direction": "debit", "account_id": str(db.cash),
                   "merchant": "Kopi Kenangan"}  # fmt: skip
    data = api.post("/transactions", json=no_category).json()
    assert data["transaction"]["category"]["id"] == str(db.food)  # from the "kopi" rule
    assert data["rule_saved"] is None


@pytest.mark.parametrize(
    ("change", "status"),
    [
        ({"account_id": "00000000-0000-0000-0000-000000000009"}, 404),
        ({"category_id": "00000000-0000-0000-0000-000000000009"}, 404),
        ({"amount_idr": 0}, 422),
        ({"direction": "out"}, 422),
        ({"occurred_at": "2026-12-12T08:05:00"}, 422),
        ({"user_id": OWNER}, 422),  # a request can never choose user_id
    ],
)
def test_create_rejects(api, db, change, status):
    body = {"amount_idr": 1000, "direction": "debit", "account_id": str(db.cash), **change}
    assert api.post("/transactions", json=body).status_code == status


def test_patch(api, db):
    tx_id = tx(db, 50000, merchant="Indomaret", note="snacks")
    data = api.patch(
        f"/transactions/{tx_id}",
        json={"category_id": str(db.shop), "note": None, "save_rule": True},
    ).json()
    assert data["transaction"]["category"]["name"] == "Shopping"
    assert data["transaction"]["note"] is None
    assert data["rule_saved"]["pattern"] == "indomaret"
    rule = db.conn.execute(
        "select created_from from public.merchant_rules where pattern = 'indomaret'"
    ).fetchone()
    assert rule["created_from"] == "edit"
    assert api.patch(f"/transactions/{tx_id}", json={"amount_idr": None}).status_code == 422


def test_patch_refuses_money_changes_inside_a_transfer(api, db):
    debit = tx(db, 100000, account=db.bca)
    credit = tx(db, 100000, account=db.gopay, direction="credit")
    link_transfer(db, debit, credit)
    response = api.patch(f"/transactions/{debit}", json={"amount_idr": 90000})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "in_transfer"
    assert api.patch(f"/transactions/{debit}", json={"note": "rent"}).status_code == 200


# --- dashboard --------------------------------------------------------------


def test_dashboard(api, db):
    month = current_month()
    previous = (month - timedelta(days=1)).replace(day=1)
    db.conn.execute(
        "insert into public.budgets (user_id, category_id, month, amount_idr) "
        "values (%s, %s, %s, 100000), (%s, %s, %s, 50000)",
        (OWNER, db.food, previous, OWNER, db.shop, previous),
    )
    tx(db, 80000, category=db.food)
    tx(db, 10000, category=db.shop)
    tx(db, 7000)  # uncategorized
    tx(db, 500000, direction="credit", account=db.gopay)  # income
    debit = tx(db, 202500, account=db.bca)
    credit = tx(db, 200000, account=db.gopay, direction="credit")
    link_transfer(db, debit, credit)
    fee(db, debit, 2500)
    raw(db, "llm")
    raw(db, "review")
    raw(db, "failed")

    data = api.get("/dashboard").json()
    assert data["month"] == f"{month.year:04d}-{month.month:02d}"
    assert data["spent_idr"] == 80000 + 10000 + 7000 + 2500  # transfers out, fee in
    assert data["income_idr"] == 500000
    assert data["budget_total_idr"] == 150000  # carried forward from last month
    assert data["budget_used_pct"] == 66  # 99500 / 150000
    assert data["review"] == {"total": 3, "llm_drafts": 1, "possible_duplicates": 1, "failed": 1}
    cats = {(c["category"] or {}).get("name"): c for c in data["by_category"]}
    assert cats["Food & drinks"]["used_pct"] == 80 and cats["Food & drinks"]["near_limit"]
    assert cats["Shopping"]["used_pct"] == 20 and not cats["Shopping"]["near_limit"]
    assert cats[None]["spent_idr"] == 7000 and cats[None]["budget_idr"] is None
    assert cats["Fees"]["spent_idr"] == 2500
    assert data["by_category"][0]["category"]["name"] == "Food & drinks"  # highest first
    accounts = {a["account"]["name"]: a for a in data["by_account"]}
    assert accounts["BCA"]["out_idr"] == 80000 + 10000 + 7000 + 202500  # fee row left out
    assert accounts["GoPay"]["in_idr"] == 500000 + 200000
    today = now_wib().date()
    assert len(data["daily"]) == today.day
    assert data["daily"][-1]["date"] == today.isoformat()
    assert data["days_left"] == data["days_in_month"] - today.day
    assert len(data["recent"]) <= 10 and data["recent"][0]["kind"] in {"transaction", "transfer"}

    # Carry forward copies once, and never into the future.
    api.get("/dashboard")
    count = db.conn.execute(
        "select count(*) as n from public.budgets where month = %s", (month,)
    ).fetchone()["n"]
    assert count == 2
    future = (month + timedelta(days=40)).replace(day=1)
    later = api.get("/dashboard", params={"month": f"{future.year:04d}-{future.month:02d}"})
    assert later.json()["budget_total_idr"] == 0 and later.json()["daily"] == []
    assert later.json()["days_left"] == later.json()["days_in_month"]


# --- review -----------------------------------------------------------------


@pytest.fixture
def queue(db):
    now = now_wib().replace(microsecond=0)
    q = SimpleNamespace()
    # An LLM draft with its log row.
    q.llm = raw(db, "llm", received=now - timedelta(minutes=1))
    q.llm_draft = tx(db, 189000, merchant="TOKO", status="review", source="llm", raw=q.llm,
                     at=now - timedelta(minutes=1))  # fmt: skip
    llm_log(db, q.llm)
    # A possible duplicate: an SMS that matches an email's transaction 40 s apart.
    email = raw(db, "parsed", received=now - timedelta(minutes=10, seconds=40), body="Email")
    q.existing = tx(db, 245000, merchant="Tokopedia", raw=email, source="regex",
                    at=now - timedelta(minutes=11))  # fmt: skip
    q.dup = raw(db, "review", sender="BCA", source="sms", received=now - timedelta(minutes=10),
                body="SMS")  # fmt: skip
    q.dup_draft = tx(db, 245000, merchant="Tokopedia", status="review", source="regex",
                     raw=q.dup, at=now - timedelta(minutes=11))  # fmt: skip
    # Failed, for each reason.
    q.blocked = raw(db, "failed", body="Kode 987654", received=now - timedelta(minutes=20))
    llm_log(db, q.blocked, mask_check="blocked")
    q.exhausted = raw(db, "failed", attempts=3, received=now - timedelta(minutes=21))
    q.llm_failed = raw(db, "failed", received=now - timedelta(minutes=22))
    llm_log(db, q.llm_failed)
    q.not_parsed = raw(db, "failed", received=now - timedelta(minutes=23))
    return q


def test_review_list(api, db, queue):
    data = api.get("/review").json()
    assert data["counts"] == {"total": 6, "llm_drafts": 1, "possible_duplicates": 1, "failed": 4}
    items = {item["id"]: item for item in data["items"]}
    assert [i["id"] for i in data["items"]][0] == str(queue.llm)  # newest first

    llm = items[str(queue.llm)]
    assert llm["kind"] == "llm_draft"
    assert llm["account"]["name"] == "BCA"  # from the sender's domain
    assert llm["drafts"][0]["amount_idr"] == 189000
    assert llm["llm"]["masked_count"] == 2  # [AMOUNT_1] twice counts once
    assert llm["body"] is None and llm["failure_reason"] is None

    dup = items[str(queue.dup)]
    assert dup["kind"] == "possible_duplicate"
    assert dup["duplicate_of"]["transaction"]["id"] == str(queue.existing)
    assert dup["duplicate_of"]["source"] == "email"
    assert dup["duplicate_of"]["same_sender"] is False
    assert dup["duplicate_of"]["seconds_apart"] == 40
    assert dup["account"] is None  # "BCA" SMS ID has no account with that sender_match

    reasons = {
        str(queue.blocked): "mask_blocked",
        str(queue.exhausted): "retries_exhausted",
        str(queue.llm_failed): "llm_failed",
        str(queue.not_parsed): "not_parsed",
    }
    for raw_id, reason in reasons.items():
        assert items[raw_id]["kind"] == "failed"
        assert items[raw_id]["failure_reason"] == reason
    assert items[str(queue.blocked)]["body"] == "Kode 987654"


def status_of(db, raw_id):
    return db.conn.execute(
        "select parse_status from public.raw_messages where id = %s", (raw_id,)
    ).fetchone()["parse_status"]


def test_confirm_with_edits_new_rows_and_rules(api, db, queue):
    body = {
        "transactions": [
            {"id": str(queue.llm_draft), "amount_idr": 190000, "direction": "debit",
             "account_id": str(db.bca), "merchant": "Toko Baru", "category_id": str(db.shop)},
            {"amount_idr": 5000, "direction": "debit", "account_id": str(db.bca),
             "merchant": "Ongkir", "category_id": str(db.shop)},
        ],
        "save_rule": True,
    }  # fmt: skip
    response = api.post(f"/review/{queue.llm}/confirm", json=body)
    assert response.status_code == 200
    data = response.json()
    assert [t["status"] for t in data["transactions"]] == ["confirmed", "confirmed"]
    assert data["transactions"][0]["amount_idr"] == 190000
    assert data["transactions"][1]["source"] == "manual"
    assert data["transactions"][1]["raw_message_id"] == str(queue.llm)
    assert {r["pattern"] for r in data["rules_saved"]} == {"toko baru", "ongkir"}
    assert status_of(db, queue.llm) == "parsed"
    # Already resolved: 409.
    assert api.post(f"/review/{queue.llm}/confirm", json=body).status_code == 409


def test_confirm_drops_drafts_left_out_and_checks_ids(api, db, queue):
    extra = tx(db, 1000, status="review", source="llm", raw=queue.llm)
    entry = {"id": str(queue.llm_draft), "amount_idr": 189000, "direction": "debit",
             "account_id": str(db.bca)}  # fmt: skip
    wrong = {**entry, "id": str(queue.dup_draft)}  # a draft of another message
    assert (
        api.post(f"/review/{queue.llm}/confirm", json={"transactions": [wrong]}).status_code == 422
    )
    assert api.post(f"/review/{queue.llm}/confirm", json={"transactions": []}).status_code == 422
    assert (
        api.post(f"/review/{queue.llm}/confirm", json={"transactions": [entry]}).status_code == 200
    )
    gone = db.conn.execute("select 1 from public.transactions where id = %s", (extra,)).fetchone()
    assert gone is None
    missing = "00000000-0000-0000-0000-000000000009"
    assert api.post(f"/review/{missing}/confirm", json={"transactions": [entry]}).status_code == 404


def test_failed_item_filled_in_by_hand(api, db, queue):
    entry = {"amount_idr": 12000, "direction": "debit", "account_id": str(db.cash)}
    data = api.post(f"/review/{queue.not_parsed}/confirm", json={"transactions": [entry]}).json()
    received = db.conn.execute(
        "select received_at from public.raw_messages where id = %s", (queue.not_parsed,)
    ).fetchone()["received_at"]
    assert data["transactions"][0]["occurred_at"] == received.astimezone(WIB).isoformat()


def test_discard(api, db, queue):
    response = api.post(f"/review/{queue.llm}/discard")
    assert response.json() == {"id": str(queue.llm), "status": "discarded"}
    assert status_of(db, queue.llm) == "discarded"
    gone = db.conn.execute(
        "select 1 from public.transactions where id = %s", (queue.llm_draft,)
    ).fetchone()
    assert gone is None
    assert api.post(f"/review/{queue.llm}/discard").status_code == 409


def test_keep_one_and_keep_both(api, db, queue):
    assert api.post(f"/review/{queue.llm}/keep-one").status_code == 409  # not a duplicate
    assert api.post(f"/review/{queue.dup}/keep-one").json()["status"] == "duplicate"
    assert (
        db.conn.execute(
            "select 1 from public.transactions where id = %s", (queue.dup_draft,)
        ).fetchone()
        is None
    )
    assert api.get(f"/transactions/{queue.existing}").status_code == 200


def test_keep_both(api, db, queue):
    data = api.post(f"/review/{queue.dup}/keep-both").json()
    assert data["transactions"][0]["id"] == str(queue.dup_draft)
    assert data["transactions"][0]["status"] == "confirmed"
    assert status_of(db, queue.dup) == "parsed"


def test_sweep_picks_up_a_stale_message(api, db):
    stale = db.conn.execute(
        "insert into public.raw_messages (user_id, source, sender, body, received_at, created_at) "
        "values (%s, 'email', 'info@bca.example.com', 'Belanja Rp 25.000 di TOKO', "
        "now() - interval '1 hour', now() - interval '1 hour') returning id",
        (OWNER,),
    ).fetchone()["id"]
    assert api.post("/sweep").json() == {"processed": 1}
    assert status_of(db, stale) == "llm"
