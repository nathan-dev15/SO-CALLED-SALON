"""User uploads: image and PDF files owned by the uploading account (P9 phase 1).

One table, files.uploads, for both customers and salon partners. Each row is
owned by the account that created it (app.user_id, which scope_of() sets for
every authenticated role), so one policy per command serves all three group
roles. Rows move pending -> ready | rejected; the S3 key moves from the
temporary path to the final path when the content check passes. The bytes
themselves live in a private bucket, never in the database.

Check constraints and the pixel/type rules live here and in the application;
autogenerate does not compare them, matching the style of 0007.

Revision ID: 0020
Revises: 0019
"""

from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None

# The roles that ever evaluate a policy on files.uploads.
SCHEMA_ROLES = "salon_customer, salon_tenant, salon_stylist, salon_platform"

# The three roles whose accounts upload. Each owns its rows by app.user_id.
UPLOADER_ROLES = ("salon_customer", "salon_tenant", "salon_stylist")

TABLE = """
    CREATE TABLE files.uploads (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        user_id uuid NOT NULL,
        original_name text NOT NULL,
        content_type text NOT NULL,
        s3_key text NOT NULL,
        size integer NOT NULL,
        status text NOT NULL DEFAULT 'pending',
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT uploads_pkey PRIMARY KEY (id),
        CONSTRAINT uploads_s3_key_key UNIQUE (s3_key),
        CONSTRAINT uploads_user_id_fkey FOREIGN KEY (user_id) REFERENCES identity.users (id),
        CONSTRAINT uploads_original_name CHECK (char_length(original_name) BETWEEN 1 AND 255),
        CONSTRAINT uploads_content_type CHECK (
            content_type IN ('image/jpeg', 'image/png', 'application/pdf')),
        CONSTRAINT uploads_size CHECK (size > 0 AND size <= 5242880),
        CONSTRAINT uploads_status CHECK (status IN ('pending', 'ready', 'rejected'))
    )
"""
INDEX = "CREATE INDEX uploads_user_id_idx ON files.uploads (user_id, created_at DESC)"

OWN = "user_id = app.current_user_id()"

# (command, USING, WITH CHECK). A command without a policy is refused. The owner
# may insert only a pending row, and may update (the server completes the row)
# but never change ownership — the column grant below keeps user_id read-only.
OWNER_POLICIES = (
    ("SELECT", OWN, None),
    ("INSERT", None, f"{OWN} AND status = 'pending'"),
    ("UPDATE", OWN, OWN),
)

GRANTS = (
    f"USAGE ON SCHEMA files TO {SCHEMA_ROLES}",
    "SELECT, INSERT ON files.uploads TO salon_customer, salon_tenant, salon_stylist",
    "UPDATE (s3_key, size, status) ON files.uploads"
    " TO salon_customer, salon_tenant, salon_stylist",
    "SELECT ON files.uploads TO salon_platform",
)


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    _run("CREATE SCHEMA files")
    _run(TABLE)
    _run(INDEX)
    _run("ALTER TABLE files.uploads ENABLE ROW LEVEL SECURITY")
    _run("ALTER TABLE files.uploads FORCE ROW LEVEL SECURITY")
    for role in UPLOADER_ROLES:
        for command, using, check in OWNER_POLICIES:
            statement = (
                f"CREATE POLICY uploads_{role}_{command.lower()} ON files.uploads"
                f" FOR {command} TO {role}"
            )
            if using:
                statement += f" USING ({using})"
            if check:
                statement += f" WITH CHECK ({check})"
            _run(statement)
    # The platform admin reads every row for moderation; it never writes.
    _run(
        "CREATE POLICY uploads_platform_select ON files.uploads"
        " FOR SELECT TO salon_platform USING (true)"
    )
    for grant in GRANTS:
        _run(f"GRANT {grant}")


def downgrade() -> None:
    _run("DROP TABLE files.uploads")  # drops its policies with it
    _run("DROP SCHEMA files")
