"""Super Admin's inbox. Nothing is sent: it lists what already happened."""

from app.core.errors import AppError
from app.core.paging import Page
from app.core.schemas import Choice, Row
from app.modules.identity.actor import Actor
from app.modules.notifications import repository
from app.modules.notifications.schemas import Inbox, ReadMark

_CATEGORIES = ["salons", "reviews"]


def _words(event) -> tuple[str, str, str]:
    """Title, sentence and the screen that deals with it."""
    kind = event.key.split(":", 1)[0]
    if kind == "salon_pending":
        return (
            "Salon waiting for approval",
            f"{event.salon} is waiting for a decision.",
            "/dashboard/tenants",
        )
    if kind == "salon_approved":
        return "Salon approved", f"{event.salon} can now take bookings.", "/dashboard/tenants"
    return (
        "New customer review",
        f"{event.salon} was rated {event.rating} out of 5.",
        "/dashboard/reviews",
    )


def inbox(actor: Actor, page: Page, state: str | None, category: str | None) -> Inbox:
    with actor.db.transaction() as session:
        events = repository.events(session)
        read = repository.read_keys(session, actor.principal.user_id)

    def wanted(event, *, by_category: bool = True) -> bool:
        if state is not None and (event.key in read) != (state == "read"):
            return False
        return not by_category or category is None or event.category == category

    matching = [event for event in events if wanted(event)]
    rows = []
    for event in matching[page.offset : page.offset + page.limit]:
        title, body, href = _words(event)
        rows.append(
            Row(
                id=event.key,
                values={
                    "category": event.category,
                    "title": title,
                    "body": body,
                    "href": href,
                    "at": event.at.isoformat(),
                    "read": event.key in read,
                },
            )
        )
    in_state = [event for event in events if wanted(event, by_category=False)]
    return Inbox(
        rows=rows,
        next_cursor=page.next_cursor(matching[page.offset : page.offset + page.limit + 1]),
        total=len(matching),
        all_total=len(events),
        unread=sum(event.key not in read for event in events),
        options={
            "category": [
                Choice(value=name, count=sum(e.category == name for e in in_state))
                for name in _CATEGORIES
            ]
        },
    )


def mark_read(actor: Actor, mark: ReadMark) -> None:
    with actor.db.transaction() as session:
        known = [event.key for event in repository.events(session)]
        if not mark.all and mark.key not in known:
            raise AppError(404)
        keys = known if mark.all else [mark.key]
        repository.mark_read(session, actor.principal.user_id, keys)
