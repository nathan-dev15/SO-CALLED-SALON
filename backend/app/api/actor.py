"""Gives management routes their `Actor`.

    @router.post("/services", dependencies=[Depends(allow(Role.TENANT_ADMIN, permission=...))])
    def create(body: ..., actor: Actor = Depends(get_actor)): ...
"""

from fastapi import Depends

from app.api.access import current_principal
from app.api.scope import CallerDatabase, caller_database
from app.api.services import get_caller
from app.core.caller import Caller
from app.modules.identity.actor import Actor
from app.modules.identity.principal import Principal


def get_actor(
    principal: Principal = Depends(current_principal),
    db: CallerDatabase = Depends(caller_database),
    caller: Caller = Depends(get_caller),
) -> Actor:
    return Actor(db, principal, caller)
