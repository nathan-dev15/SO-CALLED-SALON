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
    client_ip: str | None = None  # set only with a matched key: an address a BFF vouched for
    peer_ip: str | None = None  # the immediate TCP peer the gateway forwarded
    request_id: str | None = None

    @property
    def source_ip(self) -> str | None:
        """For audit events: the client when known, otherwise whoever connected. Always the
        full address -- an audit row must never be truncated to help a rate limiter."""
        return self.client_ip or self.peer_ip

    @property
    def trusted(self) -> bool:
        """Whether a trusted BFF key matched. Keyless callers (a phone, or an attacker,
        straight off the internet) get the loosened per-IP limits; the web keeps the tight
        ones (MOBILE_SESSION_REVIEW.md section 2.2)."""
        return self.app is not None

    @property
    def limit_ip(self) -> str | None:
        """The subject a per-IP rate limit counts against: the address a BFF vouched for when
        its key matched, otherwise the TCP peer. IPv6 is bucketed by /64 so a client handed a
        whole /64 cannot rotate inside it for free (MOBILE_SESSION_REVIEW.md G12). The full
        address is still kept for audit via `source_ip`; only the limit subject is grouped."""
        return rate_limit_subject(self.client_ip if self.app else self.peer_ip)


def parse_ip(value: str | None) -> str | None:
    """The full, canonical address, for audit. A zone id is refused (PostgreSQL `inet`)."""
    if not value or "%" in value:  # PostgreSQL `inet` refuses a zone id
        return None
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def rate_limit_subject(value: str | None) -> str | None:
    """A per-IP limit subject: IPv4 unchanged, IPv6 reduced to its /64 network so every
    address in one /64 shares a bucket. Kept beside `parse_ip` and separate from it so the
    audit address (`source_ip`) keeps its full value (MOBILE_SESSION_REVIEW.md 2.5 item 4)."""
    if value is None:
        return None
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return None
    if isinstance(address, ipaddress.IPv6Address):
        return str(ipaddress.ip_network(f"{address}/64", strict=False))
    return str(address)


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
