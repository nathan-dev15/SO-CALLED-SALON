"""Who is calling: which Next.js server, and the browser's address it passed on (design 4.5)."""

import hmac
import ipaddress
from dataclasses import dataclass
from enum import StrEnum


class BffApp(StrEnum):
    WEB = "web"
    ADMIN = "admin"


@dataclass(frozen=True)
class Caller:
    app: BffApp | None = None  # set only when the shared key matched
    client_ip: str | None = None  # set only with a matched key; per-IP limits use this
    peer_ip: str | None = None
    request_id: str | None = None

    @property
    def source_ip(self) -> str | None:
        """For audit events: the client when known, otherwise whoever connected."""
        return self.client_ip or self.peer_ip


def parse_ip(value: str | None) -> str | None:
    if not value or "%" in value:  # PostgreSQL `inet` refuses a zone id
        return None
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def identify(
    *,
    supplied_key: str | None,
    supplied_ip: str | None,
    peer_ip: str | None,
    request_id: str | None,
    web_key: str | None,
    admin_key: str | None,
) -> Caller:
    app = None
    if supplied_key:
        supplied = supplied_key.encode()
        for name, key in ((BffApp.WEB, web_key), (BffApp.ADMIN, admin_key)):
            if key and hmac.compare_digest(supplied, key.encode()):
                app = name
    return Caller(
        app=app,
        client_ip=parse_ip(supplied_ip) if app else None,
        peer_ip=parse_ip(peer_ip),
        request_id=request_id,
    )
