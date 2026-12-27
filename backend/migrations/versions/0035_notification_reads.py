"""Which platform notifications each Super Admin has read.

The notifications themselves are not stored: they are worked out from salons and reviews.
Only the read mark is, keyed by `kind:id`, and each admin sees and writes their own.

Revision ID: 0035
Revises: 0034
"""

from alembic import op

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None

OWN = "user_id = app.current_user_id()"


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    _run("""
        CREATE TABLE platform.notification_reads (
            user_id uuid NOT NULL,
            key text NOT NULL,
            read_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT notification_reads_pkey PRIMARY KEY (user_id, key),
            CONSTRAINT notification_reads_user_id_fkey FOREIGN KEY (user_id)
                REFERENCES identity.users (id) ON DELETE CASCADE,
            CONSTRAINT notification_reads_key CHECK (char_length(key) <= 80)
        )
    """)
    _run("ALTER TABLE platform.notification_reads ENABLE ROW LEVEL SECURITY")
    _run("ALTER TABLE platform.notification_reads FORCE ROW LEVEL SECURITY")
    _run(
        "CREATE POLICY notification_reads_salon_platform_select ON platform.notification_reads"
        f" FOR SELECT TO salon_platform USING ({OWN})"
    )
    _run(
        "CREATE POLICY notification_reads_salon_platform_insert ON platform.notification_reads"
        f" FOR INSERT TO salon_platform WITH CHECK ({OWN})"
    )
    _run("GRANT SELECT, INSERT ON platform.notification_reads TO salon_platform")


def downgrade() -> None:
    _run("DROP TABLE platform.notification_reads")
