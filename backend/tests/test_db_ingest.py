"""POST /ingest and the sweeper against a real Postgres with the schema applied.

Needs TEST_DATABASE_URL (a throwaway database: tables are emptied). See
supabase/README.md, "Local check", for the Docker commands; CI provides one.
The LLM is a fake provider: nothing leaves the machine.
"""

import os
from datetime import datetime
from types import SimpleNamespace
from typing import Any

import psycopg
import pytest
from psycopg.rows import dict_row

from app.db import get_conn
from app.llm import LlmUnavailable, get_provider
from app.parsers import PARSERS, ParsedTransaction
from app.timeutil import WIB

TEST_DB = os.environ.get("TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.db,
    pytest.mark.skipif(not TEST_DB, reason="TEST_DATABASE_URL not set"),
]

OWNER = "00000000-0000-0000-0000-000000000000"
TOKEN = {"X-Ingest-Token": "fake-ingest-token"}
SENDER = "bank@test.example.com"
BODY = (
    "Pembayaran Rp 189.000 ke SHOPEE ID berhasil dari rek 9876543210. "
    "Saldo Rp 4.120.500. Ref 88812345"
)
# Ids of the rows the conn fixture seeds.
SEED: dict[str, Any] = {}
DRAFT = {"transactions": [{"amount": "[AMOUNT_1]", "direction": "debit", "merchant": "SHOPEE ID"}]}


class FakeProvider:
    provider = "cloudflare"
    model = "fake-model"

    def __init__(self, answer: Any = DRAFT) -> None:
        self.answer = answer
        self.seen: list[str] = []

    def complete(self, masked_text: str) -> dict[str, Any]:
        self.seen.append(masked_text)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


@pytest.fixture
def conn():
    with psycopg.connect(
        TEST_DB, row_factory=dict_row, autocommit=True, prepare_threshold=None
    ) as c:
        c.execute(
            "truncate public.transactions, public.llm_requests, public.raw_messages, "
            "public.parsers, public.merchant_rules, public.budgets, public.accounts, "
            "public.categories cascade"
        )
        account = c.execute(
            "insert into public.accounts (user_id, name, type, sender_match) "
            "values (%s, 'Test', 'bank', 'test.example.com') returning id",
            (OWNER,),
        ).fetchone()
        category = c.execute(
            "insert into public.categories (user_id, name) values (%s, 'Shopping') returning id",
            (OWNER,),
        ).fetchone()
        c.execute(
            "insert into public.merchant_rules (user_id, category_id, pattern, created_from) "
            "values (%s, %s, 'shopee', 'manual')",
            (OWNER, category["id"]),
        )
        SEED.update(account_id=account["id"], category_id=category["id"])
        yield c


@pytest.fixture
def api(client, conn):
    state = SimpleNamespace(client=client, provider=FakeProvider())

    def test_conn():
        yield conn

    client.app.dependency_overrides[get_conn] = test_conn
    client.app.dependency_overrides[get_provider] = lambda: state.provider
    return state


def post(api, body=BODY, sender=SENDER, **extra):
    payload = {"source": "email", "sender": sender, "body": body, **extra}
    return api.client.post("/ingest", json=payload, headers=TOKEN)


def raw_row(conn, raw_id):
    return conn.execute("select * from public.raw_messages where id = %s", (raw_id,)).fetchone()


def llm_rows(conn, raw_id):
    return conn.execute(
        "select * from public.llm_requests where raw_message_id = %s", (raw_id,)
    ).fetchall()


def test_llm_draft(api, conn):
    response = post(api)
    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "llm"
    assert data["replay"] is False
    [tx] = data["transactions"]
    assert tx["amount_idr"] == 189_000
    assert tx["direction"] == "debit"
    assert tx["merchant"] == "SHOPEE ID"
    assert tx["status"] == "review"
    assert tx["occurred_at"].endswith("+07:00")

    raw = raw_row(conn, data["raw_message_id"])
    assert raw["parse_status"] == "llm"
    assert raw["parse_attempts"] == 1
    [log] = llm_rows(conn, raw["id"])
    assert log["mask_check"] == "passed"
    assert log["response_json"] == DRAFT
    # What the LLM saw: placeholders only.
    [seen] = api.provider.seen
    assert seen == log["masked_text"]
    for secret in ("189.000", "9876543210", "4.120.500", "88812345"):
        assert secret not in seen
    db_tx = conn.execute("select * from public.transactions where id = %s", (tx["id"],)).fetchone()
    assert db_tx["source"] == "llm"
    assert db_tx["account_id"] == SEED["account_id"]
    assert db_tx["category_id"] == SEED["category_id"]


def test_every_row_belongs_to_the_owner(api, conn):
    post(api)
    for table in ("raw_messages", "transactions", "llm_requests"):
        owners = conn.execute(f"select distinct user_id::text as u from public.{table}").fetchall()
        assert [row["u"] for row in owners] == [OWNER]


def test_llm_timeout_leaves_message_pending(api, conn):
    api.provider = FakeProvider(LlmUnavailable("ReadTimeout"))
    response = post(api)
    assert response.status_code == 202
    data = response.json()
    assert data["status"] == "pending"
    assert data["transactions"] == []
    raw = raw_row(conn, data["raw_message_id"])
    assert raw["parse_status"] == "pending"
    assert raw["parse_attempts"] == 1
    [log] = llm_rows(conn, raw["id"])
    assert log["response_json"] is None


def test_blocked_by_masking(api, conn):
    response = post(api, body="Kode unik 987654 untuk Rp 10.000")
    assert response.status_code == 202
    assert response.json()["status"] == "failed"
    [log] = llm_rows(conn, response.json()["raw_message_id"])
    assert log["mask_check"] == "blocked"
    assert log["response_json"] is None
    assert api.provider.seen == []  # nothing was sent


def test_no_matching_account(api, conn):
    response = post(api, sender="someone@elsewhere.example.org")
    assert response.status_code == 202
    assert response.json()["status"] == "failed"
    assert llm_rows(conn, response.json()["raw_message_id"]) == []
    assert api.provider.seen == []


def test_llm_disabled(api, conn):
    api.provider = None
    response = post(api)
    assert response.status_code == 202
    assert response.json()["status"] == "failed"


def test_empty_llm_answer_fails(api, conn):
    api.provider = FakeProvider({"transactions": []})
    response = post(api)
    assert response.json()["status"] == "failed"
    [log] = llm_rows(conn, response.json()["raw_message_id"])
    assert log["response_json"] == {"transactions": []}


def test_replay_returns_the_original(api, conn):
    first = post(api).json()
    second = post(api)
    assert second.status_code == 200
    data = second.json()
    assert data["replay"] is True
    assert data["raw_message_id"] == first["raw_message_id"]
    assert data["status"] == "llm"
    assert len(data["transactions"]) == 1
    assert conn.execute("select count(*) as n from public.raw_messages").fetchone()["n"] == 1
    assert len(api.provider.seen) == 1


@pytest.fixture
def fake_parser(conn, monkeypatch):
    found: list[ParsedTransaction] = []
    monkeypatch.setitem(PARSERS, "fake_bank", lambda message: list(found))
    conn.execute(
        "insert into public.parsers (user_id, sender_match, name) "
        "values (%s, 'test.example.com', 'fake_bank')",
        (OWNER,),
    )
    return found


def test_regex_parser_confirms(api, conn, fake_parser):
    at = datetime(2026, 12, 12, 10, 22, tzinfo=WIB)
    fake_parser.append(ParsedTransaction(189_000, "debit", "SHOPEE ID", at))
    response = post(api)
    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "parsed"
    assert data["transactions"][0]["status"] == "confirmed"
    assert api.provider.seen == []  # the LLM is not needed


def test_regex_possible_duplicate_goes_to_review(api, conn, fake_parser):
    at = datetime(2026, 12, 12, 10, 22, tzinfo=WIB)
    conn.execute(
        "insert into public.transactions (user_id, account_id, amount_idr, direction, "
        "occurred_at, source) values (%s, %s, 189000, 'debit', %s, 'manual')",
        (OWNER, SEED["account_id"], datetime(2026, 12, 12, 10, 23, tzinfo=WIB)),
    )
    fake_parser.append(ParsedTransaction(189_000, "debit", "SHOPEE ID", at))
    response = post(api)
    data = response.json()
    assert response.status_code == 201
    assert data["status"] == "review"
    assert data["transactions"][0]["status"] == "review"


def test_empty_parser_result_falls_back_to_llm(api, conn, fake_parser):
    assert post(api).json()["status"] == "llm"


def insert_stale(conn, body="Belanja Rp 25.000 di TOKO CONTOH"):
    return conn.execute(
        "insert into public.raw_messages (user_id, source, sender, body, received_at, created_at) "
        "values (%s, 'email', %s, %s, now() - interval '1 hour', now() - interval '1 hour') "
        "returning id",
        (OWNER, SENDER, body),
    ).fetchone()["id"]


def test_ingest_sweeps_one_stale_message_after_the_new_one(api, conn):
    stale_id = insert_stale(conn)
    response = post(api)
    assert response.json()["status"] == "llm"
    assert len(api.provider.seen) == 2
    assert BODY.split()[0] in api.provider.seen[0]  # the new message went first
    assert raw_row(conn, stale_id)["parse_status"] == "llm"


def test_cron_sweep(api, conn):
    stale_ids = [insert_stale(conn, f"Belanja Rp {n}5.000 di TOKO CONTOH") for n in range(3)]
    unauthorized = api.client.get("/cron/sweep")
    assert unauthorized.status_code == 401
    response = api.client.get("/cron/sweep", headers={"Authorization": "Bearer fake-cron-secret"})
    assert response.status_code == 200
    assert response.json() == {"processed": 3}
    for stale_id in stale_ids:
        row = raw_row(conn, stale_id)
        assert row["parse_status"] == "llm"
        assert row["parse_attempts"] == 1


def test_exhausted_message_becomes_failed(api, conn):
    stale_id = insert_stale(conn)
    conn.execute(
        "update public.raw_messages set parse_attempts = 3, "
        "last_attempt_at = now() - interval '1 hour' where id = %s",
        (stale_id,),
    )
    response = api.client.get("/cron/sweep", headers={"Authorization": "Bearer fake-cron-secret"})
    assert response.json() == {"processed": 0}
    assert raw_row(conn, stale_id)["parse_status"] == "failed"
