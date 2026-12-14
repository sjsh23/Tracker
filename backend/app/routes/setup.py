"""Accounts, categories and the category suggestion (docs/api.md sections 6 and 8).

Only the reads the P0 screens need; editing them comes with the setup screens (step 7).
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app import repo
from app.auth import require_owner
from app.db import get_conn
from app.queries import setup
from app.timeutil import iso_wib

router = APIRouter(dependencies=[Depends(require_owner)])
Conn = Annotated[repo.Conn, Depends(get_conn)]


@router.get("/accounts")
def list_accounts(conn: Conn) -> dict[str, Any]:
    return {
        "items": [
            {
                "id": str(row["id"]),
                "name": row["name"],
                "type": row["type"],
                "sender_match": row["sender_match"],
                "created_at": iso_wib(row["created_at"]),
            }
            for row in setup.accounts(conn)
        ]
    }


@router.get("/categories")
def list_categories(conn: Conn) -> dict[str, Any]:
    return {
        "items": [
            {
                "id": str(row["id"]),
                "name": row["name"],
                "parent_id": str(row["parent_id"]) if row["parent_id"] else None,
                "created_at": iso_wib(row["created_at"]),
            }
            for row in setup.categories(conn)
        ]
    }


@router.get("/categories/suggest")
def suggest_category(
    conn: Conn, merchant: Annotated[str, Query(max_length=200)] = ""
) -> dict[str, Any]:
    rule = setup.rule_for_merchant(conn, merchant.strip()) if merchant.strip() else None
    return {
        "merchant": merchant,
        "rule": {"id": str(rule["id"]), "pattern": rule["pattern"]} if rule else None,
        "category": (
            {"id": str(rule["category_id"]), "name": rule["category_name"]} if rule else None
        ),
    }
