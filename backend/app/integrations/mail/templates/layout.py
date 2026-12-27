"""The one layout every email uses, and the small helpers its text needs.

A link's token is in the URL fragment, which browsers do not send to a server.
"""

from datetime import timedelta
from html import escape

from app.integrations.mail.sender import OutgoingEmail


def link(web_base_url: str, path: str, token: str) -> str:
    return f"{web_base_url.rstrip('/')}{path}#token={token}"


def notice(*, to: str, subject: str, name: str, body: str, closing: str) -> OutgoingEmail:
    """A message with no link and no token, so nothing in it can be used by someone else."""
    return _page(to, subject, name, body, _paragraphs(body), closing)


def link_notice(
    *, to: str, subject: str, name: str, intro: str, action: str, url: str, closing: str
) -> OutgoingEmail:
    """A message with one link to act on."""
    html = f'<p>{escape(intro)}</p>\n<p><a href="{escape(url)}">{escape(action)}</a></p>\n'
    return _page(to, subject, name, f"{intro}\n\n{action}:\n{url}", html, closing)


def _page(
    to: str, subject: str, name: str, text: str, html: str, closing: str
) -> OutgoingEmail:
    """The frame of every email: greeting, the message, a closing line."""
    name = one_line(name)
    greeting = f"Hello {name}," if name else "Hello,"
    return OutgoingEmail(
        to=to,
        subject=subject,
        text=f"{greeting}\n\n{text}\n\n{closing}\n",
        html=(
            "<!doctype html>\n<html>\n<body>\n"
            f"<p>{escape(greeting)}</p>\n"
            f"{html}"
            f"<p>{escape(closing)}</p>\n"
            "</body>\n</html>\n"
        ),
    )


def _paragraphs(text: str) -> str:
    """HTML for a body: blank lines start a paragraph, single line breaks stay line breaks."""
    return "".join(
        "<p>" + "<br>\n".join(escape(line) for line in block.split("\n")) + "</p>\n"
        for block in text.split("\n\n")
    )


def one_line(value: str) -> str:
    """Names are typed by users: no line breaks or control characters reach a header."""
    return "".join(char for char in " ".join(value.split()) if char.isprintable())


def duration(value: timedelta) -> str:
    minutes = int(value.total_seconds() // 60)
    if minutes % 60 == 0:
        hours = minutes // 60
        return f"{hours} hour" if hours == 1 else f"{hours} hours"
    return f"{minutes} minutes"
