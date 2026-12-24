"""Audit `changes` must survive the JSON column (a Decimal price caused a 500 on PostgreSQL)."""

from datetime import date
from decimal import Decimal
from uuid import UUID

from app.db.audit import json_safe


def test_a_price_a_date_and_an_id_become_text():
    plan_id = UUID("4a2b8c1e-9d4a-4f6b-8a2c-1e5d7f9b0c3b")
    given = {"price": Decimal("1200.50"), "on": date(2026, 12, 25), "id": plan_id, "n": 3}
    expected = {"price": "1200.50", "on": "2026-12-25", "id": str(plan_id), "n": 3}
    assert json_safe(given) == expected


def test_nothing_gives_an_empty_object():
    assert json_safe(None) == {}
