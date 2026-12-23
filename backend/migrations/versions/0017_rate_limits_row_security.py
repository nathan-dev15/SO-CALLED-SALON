"""Row security on identity.rate_limits, the one table that had none (L-3).

The table holds keyed hashes and counts only, but "every table is forced" is an invariant the
catalogue test checks, and an exception is easy to forget. Access stays exactly as granted in
0002: the rate limiter role reads, inserts and updates, the cleanup worker reads the expiry
columns and deletes. Policies are written per command so neither role gains anything.

Revision ID: 0017
Revises: 0016
"""

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

TABLE = "identity.rate_limits"
POLICIES = (
    ("rate_limits_ratelimit_select", "SELECT", "salon_ratelimit", "USING (true)"),
    ("rate_limits_ratelimit_insert", "INSERT", "salon_ratelimit", "WITH CHECK (true)"),
    (
        "rate_limits_ratelimit_update",
        "UPDATE",
        "salon_ratelimit",
        "USING (true) WITH CHECK (true)",
    ),
    ("rate_limits_worker_select", "SELECT", "salon_worker", "USING (true)"),
    ("rate_limits_worker_delete", "DELETE", "salon_worker", "USING (true)"),
)


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    _run(f"ALTER TABLE {TABLE} ENABLE ROW LEVEL SECURITY")
    _run(f"ALTER TABLE {TABLE} FORCE ROW LEVEL SECURITY")
    for name, command, role, clause in POLICIES:
        _run(f"CREATE POLICY {name} ON {TABLE} AS PERMISSIVE FOR {command} TO {role} {clause}")


def downgrade() -> None:
    for name, *_ in POLICIES:
        _run(f"DROP POLICY {name} ON {TABLE}")
    _run(f"ALTER TABLE {TABLE} NO FORCE ROW LEVEL SECURITY")
    _run(f"ALTER TABLE {TABLE} DISABLE ROW LEVEL SECURITY")
