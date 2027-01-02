"""Transactions with a database role and a tenant scope (DATABASE_DESIGN.md 3.2 and 4.2).

    with database.transaction(DbRole.TENANT, Scope(user_id=..., tenant_id=...)) as session:
        ...

The role and the scope last only until the transaction ends, so a pooled connection carries
nothing over. Scope values come from the session record, never from the request.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from uuid import UUID

from psycopg.errors import DeadlockDetected
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.db.roles import ADMIN_API_ROLES, API_ROLES, DbRole

STATEMENT_TIMEOUT_MS = 5000
LOCK_TIMEOUT_MS = 3000
_ALLOWED = "allowed_roles"


@dataclass(frozen=True)
class Scope:
    user_id: UUID | None = None
    tenant_id: UUID | None = None
    stylist_id: UUID | None = None
    branch_id: UUID | None = None


class Database:
    """One connection pool with one login credential.

    `roles` lists what a transaction may switch to. It is empty for the worker and operator
    logins, which hold their privileges directly.
    """

    def __init__(
        self,
        url: str,
        roles: frozenset[DbRole] = frozenset(),
        *,
        pool_size: int = 5,
        max_overflow: int = 5,
    ) -> None:
        self.roles = roles
        self.engine = create_engine(
            url,
            isolation_level="READ COMMITTED",
            pool_size=pool_size,
            max_overflow=max_overflow,
            pool_pre_ping=True,
            hide_parameters=True,  # bound values can be personal data or hashes
            connect_args={
                "options": (
                    f"-c timezone=UTC -c statement_timeout={STATEMENT_TIMEOUT_MS}"
                    f" -c lock_timeout={LOCK_TIMEOUT_MS}"
                )
            },
        )

    @contextmanager
    def transaction(
        self, role: DbRole | None = None, scope: Scope = Scope()
    ) -> Iterator[Session]:
        """Commits when the block ends normally and rolls back when it raises."""
        if role is None and self.roles:
            raise ValueError("This database needs a role for every transaction")
        with Session(self.engine, expire_on_commit=False) as session, session.begin():
            session.info[_ALLOWED] = self.roles
            if role is not None:
                switch_role(session, role)
            set_scope(session, scope)
            yield session

    def run[T](
        self, work: Callable[[Session], T], role: DbRole | None = None, scope: Scope = Scope()
    ) -> T:
        """Run `work` in a transaction, once more if it was chosen as a deadlock victim.

        `work` can therefore run twice and must have no effect outside the database.
        """
        try:
            with self.transaction(role, scope) as session:
                return work(session)
        except OperationalError as error:
            if not isinstance(error.orig, DeadlockDetected):
                raise
        with self.transaction(role, scope) as session:
            return work(session)

    def ping(self) -> bool:
        """For `/health/ready`."""
        try:
            with self.engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except OperationalError:
            return False
        return True

    def dispose(self) -> None:
        self.engine.dispose()


def api_database(url: str, **pool: int) -> Database:
    """`DATABASE_URL`: public, owner, stylist, customer and sign-in requests."""
    return Database(url, API_ROLES, **pool)


def admin_database(url: str, **pool: int) -> Database:
    """`ADMIN_DATABASE_URL`: Super Admin sign-in and admin routes."""
    return Database(url, ADMIN_API_ROLES, **pool)


def switch_role(session: Session, role: DbRole) -> None:
    """Change role inside a transaction, for example to create an account and then a row for it."""
    role = DbRole(role)  # the name goes into SQL text, so only known values pass
    if role not in session.info[_ALLOWED]:
        raise ValueError(f"This database cannot take the role {role}")
    session.flush()  # pending objects are written under the role they were added with
    session.execute(text(f"SET LOCAL ROLE {role.value}"))


def set_scope(session: Session, scope: Scope) -> None:
    """Set every context value; an absent one becomes empty, which matches no row."""
    session.flush()
    session.execute(
        text(
            "SELECT set_config('app.user_id', :user_id, true),"
            " set_config('app.tenant_id', :tenant_id, true),"
            " set_config('app.stylist_id', :stylist_id, true),"
            " set_config('app.branch_id', :branch_id, true)"
        ),
        {
            name: "" if value is None else str(value)
            for name, value in (
                ("user_id", scope.user_id),
                ("tenant_id", scope.tenant_id),
                ("stylist_id", scope.stylist_id),
                ("branch_id", scope.branch_id),
            )
        },
    )


def try_advisory_lock(session: Session, namespace: str, key: UUID) -> bool:
    """`advisory_lock` without waiting. False when another transaction holds it."""
    return session.execute(
        text("SELECT pg_try_advisory_xact_lock(hashtextextended(:name, 0))"),
        {"name": f"{namespace}:{key}"},
    ).scalar_one()


def advisory_lock(session: Session, namespace: str, key: UUID, *, shared: bool = False) -> None:
    """Transaction-scoped lock on (namespace, id), released at commit or rollback.

    Booking order is customer, tenant, then stylists by ascending id (design 4.2).
    """
    _advisory_lock(session, f"{namespace}:{key}", shared=shared)


def advisory_lock_text(session: Session, namespace: str, key: str, *, shared: bool = False) -> None:
    """Like `advisory_lock`, but keyed by an arbitrary string (for example an email address).

    Used to serialise concurrent registration or resend requests for the same address.
    """
    _advisory_lock(session, f"{namespace}:{key}", shared=shared)


def _advisory_lock(session: Session, name: str, *, shared: bool) -> None:
    function = "pg_advisory_xact_lock_shared" if shared else "pg_advisory_xact_lock"
    session.execute(text(f"SELECT {function}(hashtextextended(:name, 0))"), {"name": name})
