"""Alembic environment. Connects as `salon_migrator` and works as `salon_owner`."""

from alembic import context
from sqlalchemy import create_engine, pool, text

from app.db import models  # noqa: F401  (registers the tables for autogenerate checks)
from app.db.base import SCHEMAS, Base
from app.db.envfile import load_env
from app.db.roles import OWNER_ROLE


def _include_name(name, type_, parent_names):
    # Only the application schemas: `public` holds PostGIS objects and the version table.
    return name in SCHEMAS if type_ == "schema" else True


def run() -> None:
    url = context.config.attributes.get("url") or load_env().get("MIGRATION_DATABASE_URL")
    if not url:
        raise RuntimeError("MIGRATION_DATABASE_URL is not set")
    engine = create_engine(url, poolclass=pool.NullPool, hide_parameters=True)
    try:
        with engine.connect() as connection:
            connection.execute(text(f"SET ROLE {OWNER_ROLE}"))
            connection.commit()
            context.configure(
                connection=connection,
                target_metadata=Base.metadata,
                include_schemas=True,
                include_name=_include_name,
                transaction_per_migration=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    raise RuntimeError("Offline mode is not supported")
run()
