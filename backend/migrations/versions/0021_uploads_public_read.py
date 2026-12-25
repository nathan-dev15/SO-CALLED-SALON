"""Anonymous read of finished uploads (Product Owner decision, 2026-12-25).

Finished files are anonymously readable in S3; see docs/uploads/PUBLIC_FILES.md.
This mirrors that in the database so the unauthenticated route
`GET /api/v1/public/uploads/{id}` can resolve one file's key without a session.

Deliberately narrow:
  * SELECT only. salon_public can never insert, update or delete.
  * `status = 'ready'` only. A pending or rejected row stays invisible, so a
    temporary key can never be turned into a URL.
  * The route reads one row by primary key and no endpoint lists for salon_public,
    so this grant does not make the table enumerable through the API.

It does let anyone holding an upload's uuid learn that file's original name, size
and type. That is accepted: the bytes themselves are already world-readable.

Revision ID: 0021
Revises: 0020
"""

from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None

READY = "status = 'ready'"


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    _run("GRANT USAGE ON SCHEMA files TO salon_public")
    _run("GRANT SELECT ON files.uploads TO salon_public")
    _run(
        "CREATE POLICY uploads_public_select ON files.uploads"
        f" FOR SELECT TO salon_public USING ({READY})"
    )


def downgrade() -> None:
    _run("DROP POLICY uploads_public_select ON files.uploads")
    _run("REVOKE SELECT ON files.uploads FROM salon_public")
    _run("REVOKE USAGE ON SCHEMA files FROM salon_public")
