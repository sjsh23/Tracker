"""The sweep's budget rule, with a fake clock and fake claims (no database)."""

import pytest

from app import pipeline


class FakeConn:
    class info:  # noqa: N801 (mimics psycopg's conn.info)
        transaction_status = pipeline.TransactionStatus.IDLE

    def rollback(self):
        pass


@pytest.fixture
def fake(monkeypatch):
    state = {"now": 0.0, "claimed": [], "rows": [{"id": i} for i in range(10)], "fail": set()}

    def claim(conn):
        if not state["rows"]:
            return None
        row = state["rows"].pop(0)
        state["claimed"].append(row["id"])
        return row

    def process(conn, row, provider):
        state["now"] += 8  # each row takes a full Groq timeout
        if row["id"] in state["fail"]:
            raise RuntimeError("boom")
        return "llm"

    monkeypatch.setattr(pipeline.repo, "claim_one_stale", claim)
    monkeypatch.setattr(pipeline, "process_claimed", process)
    return state


def run(state, max_rows, budget):
    return pipeline.sweep_stale(
        FakeConn(), max_rows=max_rows, deadline=budget, provider=None, clock=lambda: state["now"]
    )


def test_stops_at_row_cap(fake):
    assert run(fake, max_rows=3, budget=1000) == 3
    assert fake["claimed"] == [0, 1, 2]


def test_needs_groq_timeout_plus_two_seconds_left(fake):
    # 9.9 s left: less than 8 + 2, so nothing is claimed (a claim would burn an attempt).
    assert run(fake, max_rows=3, budget=9.9) == 0
    assert fake["claimed"] == []


def test_claims_only_while_time_allows(fake):
    # 30 s: claim at 0 (30 left) and 8 (22 left) and 16 (14 left); at 24 only 6 are left.
    assert run(fake, max_rows=20, budget=30) == 3


def test_stops_when_nothing_is_stale(fake):
    fake["rows"] = [{"id": "only"}]
    assert run(fake, max_rows=5, budget=1000) == 1


def test_an_error_does_not_stop_the_loop(fake):
    fake["fail"] = {1}
    assert run(fake, max_rows=3, budget=1000) == 2
    assert fake["claimed"] == [0, 1, 2]
