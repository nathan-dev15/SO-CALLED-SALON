"""The signed-in caller of a management use case: their database scope and audit trail."""

from collections.abc import Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.caller import Caller
from app.db.audit import record_event
from app.db.roles import DbRole
from app.modules.identity.principal import Principal


class ScopedDatabase(Protocol):
    """`app.api.scope.CallerDatabase`: role and context come from the session record."""

    @property
    def role(self) -> DbRole: ...

    def transaction(self) -> AbstractContextManager[Session]: ...


@dataclass(frozen=True)
class Actor:
    db: ScopedDatabase
    principal: Principal
    caller: Caller

    @property
    def tenant_id(self) -> UUID:
        """The session's business. `caller_database` has refused a staff session without one."""
        return self.principal.tenant_id

    def audit(
        self,
        session: Session,
        action: str,
        entity_type: str,
        entity_id: UUID | None,
        *,
        tenant_id: UUID | None = None,
        changes: Mapping[str, Any] | None = None,
    ) -> None:
        """In the caller's transaction. `changes` must hold no personal data."""
        record_event(
            session,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            tenant_id=tenant_id or self.principal.tenant_id,
            actor_user_id=self.principal.user_id,
            actor_role=self.principal.role,
            changes=changes,
            request_id=self.caller.request_id,
            source_ip=self.caller.source_ip,
        )
