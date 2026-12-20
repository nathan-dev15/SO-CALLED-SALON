"""Stand-ins for the database in unit tests. No SQL runs; repositories are replaced."""

from contextlib import contextmanager
from types import SimpleNamespace
from uuid import uuid4

from app.core.caller import Caller
from app.core.permissions import Role
from app.db.roles import DbRole
from app.modules.identity.actor import Actor
from app.modules.identity.principal import Principal


class Database:
    """Records the role of each transaction, and whether it committed."""

    def __init__(self, role=DbRole.TENANT):
        self.role = role
        self.opened: list = []
        self.committed = 0
        self.rolled_back = 0
        self.session = SimpleNamespace(role=role)

    @contextmanager
    def transaction(self, role=None, scope=None):
        self.opened.append(role or self.role)
        self.session.role = role or self.role
        try:
            yield self.session
        except Exception:
            self.rolled_back += 1
            raise
        self.committed += 1


class Limiter:
    def __init__(self, refuse: str | None = None):
        self.refuse = refuse
        self.counted: list[tuple[str, str]] = []

    def count(self, checks):
        from app.core.errors import AppError

        for limit, subject in checks:
            if limit.name == self.refuse:
                raise AppError(429, headers={"Retry-After": "60"})
            self.counted.append((limit.name, subject))


class Tokens:
    """In place of `app.db.tokens`."""

    def __init__(self, consumed=None, accepted=None):
        self.issued: list[dict] = []
        self.consumed_with: list[dict] = []
        self.consumed = consumed
        self.accepted = accepted  # a pair, None, or an exception to raise

    def issue_token(self, session, **arguments):
        token_id = uuid4()
        self.issued.append(arguments | {"id": token_id, "db_role": session.role})
        return token_id

    def consume_token(self, session, **arguments):
        self.consumed_with.append(arguments)
        return self.consumed

    def accept_invitation(self, session, *, token_hash):
        self.consumed_with.append({"token_hash": token_hash, "db_role": session.role})
        if isinstance(self.accepted, Exception):
            raise self.accepted
        return self.accepted


class AuditedActor(Actor):
    """Keeps audit events in a list instead of writing them."""

    def audit(self, session, action, entity_type, entity_id, *, tenant_id=None, changes=None):
        self.events.append((action, entity_id, tenant_id or self.principal.tenant_id, changes))


def actor(role=Role.TENANT_ADMIN, **principal) -> AuditedActor:
    database_role = {
        Role.CUSTOMER: DbRole.CUSTOMER,
        Role.TENANT_ADMIN: DbRole.TENANT,
        Role.STYLIST: DbRole.STYLIST,
        Role.SUPER_ADMIN: DbRole.PLATFORM,
    }[role]
    values = {"user_id": uuid4(), "role": role, "mfa_verified": role is Role.SUPER_ADMIN}
    if role in (Role.TENANT_ADMIN, Role.STYLIST):
        values["tenant_id"] = uuid4()
    if role is Role.STYLIST:
        values["stylist_id"] = uuid4()
    made = AuditedActor(Database(database_role), Principal(**values | principal), Caller())
    object.__setattr__(made, "events", [])
    return made


def switching(monkeypatch, module) -> list:
    """Replace `switch_role` and `advisory_lock` in a service module; returns what was locked."""
    locks: list = []

    def switch_role(session, role):
        session.role = role

    if hasattr(module, "switch_role"):
        monkeypatch.setattr(module, "switch_role", switch_role)
    monkeypatch.setattr(
        module, "advisory_lock", lambda session, namespace, key: locks.append((namespace, key))
    )
    return locks
