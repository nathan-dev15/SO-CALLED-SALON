"""The SQL billing sends to PostgreSQL, checked without a database.

`assign_plan` once returned a column of `platform.plans` from an UPDATE of `salon.tenants` that did
not read that table. PostgreSQL refuses that ("missing FROM-clause entry for table"), so every plan
assignment failed with a 500. No unit test saw it because the route tests replace the repository
with a stub, and the database tests that would have run it need a PostgreSQL server.
"""

import re
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import update
from sqlalchemy.dialects import postgresql

from app.db.models.catalogue import Plan
from app.db.models.salon import Tenant
from app.modules.billing import repository


def compiled(statement) -> str:
    return str(statement.compile(dialect=postgresql.dialect()))


def unreadable_tables(sql: str) -> set[str]:
    """Tables whose columns a statement uses although it neither updates nor selects from them.

    A rough scan of the compiled text, not a parser: it does not know which (sub)query a table
    belongs to. It is enough to catch the mistake above.
    """
    used = set(re.findall(r"\b([a-z_]+\.[a-z_]+)\.[a-z_]+\b", sql))
    readable = set(re.findall(r"\b(?:UPDATE|FROM)\s+([a-z_]+\.[a-z_]+)", sql))
    return used - readable


def statement_sent_by_assign_plan():
    class Capture:
        statement = None

        def execute(self, statement):
            self.statement = statement
            return SimpleNamespace(first=lambda: None)

    capture = Capture()
    repository.assign_plan(capture, uuid4(), uuid4())
    return capture.statement


def test_assign_plan_reads_every_table_it_returns_a_column_of():
    sql = compiled(statement_sent_by_assign_plan())

    assert "platform.plans" in sql, "the answer is meant to name the plan"
    assert unreadable_tables(sql) == set(), sql


def test_assign_plan_only_touches_a_salon_that_can_trade():
    sql = compiled(statement_sent_by_assign_plan())

    assert "rejected_at IS NULL" in sql
    assert "subscription_status !=" in sql


def test_the_scan_catches_the_statement_that_failed_on_postgresql():
    broken = update(Tenant).values(plan_id=uuid4()).returning(Tenant.id, Plan.name)

    assert unreadable_tables(compiled(broken)) == {"platform.plans"}
