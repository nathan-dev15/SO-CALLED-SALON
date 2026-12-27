"""The one layout every email uses, and the small helpers its text needs.

A link's token is in the URL fragment, which browsers do not send to a server.
"""

from collections.abc import Sequence
from datetime import timedelta
from html import escape

from app.integrations.mail.sender import OutgoingEmail


def link(web_base_url: str, path: str, token: str) -> str:
    return f"{web_base_url.rstrip('/')}{path}#token={token}"


BRAND = "SO-CALLED PRO"

_INK, _LIME, _IVORY, _LINE, _MUTED = "#171c19", "#d6ed94", "#f4f3ed", "#dfe2d9", "#58665b"
_FONT = "font-family:Manrope,'Segoe UI',Helvetica,Arial,sans-serif"
# Mail apps that ignore this still get a layout that fits: every width below is fluid.
_PHONE = (
    "@media (max-width: 480px) {"
    " .outer { padding: 8px !important; }"
    " .pad { padding-left: 22px !important; padding-right: 22px !important; }"
    " .title { font-size: 25px !important; }"
    " .digit { width: 36px !important; height: 50px !important; font-size: 24px !important; }"
    " }"
)


def notice(
    *,
    to: str,
    subject: str,
    name: str,
    heading: str,
    why: str,
    body: str,
    closing: str,
    details: Sequence[tuple[str, str]] = (),
) -> OutgoingEmail:
    """A message with no link and no token, so nothing in it can be used by someone else."""
    text = body
    html = _paragraphs(body)
    if details:
        text += "\n\n" + "\n".join(f"{label}: {value}" for label, value in details)
        html += _rows(details)
    return _page(to, subject, name, heading, why, text, html + _quiet(closing), closing)


def link_notice(
    *,
    to: str,
    subject: str,
    name: str,
    heading: str,
    why: str,
    intro: str,
    action: str,
    url: str,
    closing: str,
) -> OutgoingEmail:
    """A message with one link to act on."""
    button = (
        f'<p style="margin:0 0 22px"><a href="{escape(url)}" style="display:block;'
        f"background:{_INK};color:#ffffff;border-radius:14px;padding:16px 20px;"
        f'text-align:center;font-weight:800;text-decoration:none">{escape(action)}</a></p>\n'
    )
    html = _paragraphs(intro) + button + _quiet(closing)
    return _page(to, subject, name, heading, why, f"{intro}\n\n{action}:\n{url}", html, closing)


def code_notice(
    *,
    to: str,
    subject: str,
    name: str,
    heading: str,
    why: str,
    intro: str,
    code: str,
    validity: str,
    steps: Sequence[str],
    closing: str,
) -> OutgoingEmail:
    """A one-time code to read out or copy. No link: the code is all there is."""
    # Written whole as well as boxed: it is what a mail app finds, and what pastes cleanly.
    whole = f"Your code is {code}"
    boxes = "".join(
        f'<td class="digit" align="center" width="44" height="56" style="width:44px;'
        f"height:56px;background:#ffffff;color:{_INK};border-radius:10px;font-size:28px;"
        f'font-weight:800;{_FONT}">{escape(digit)}</td>'
        for digit in code
    )
    hero = (
        f'<p style="margin:26px 0 8px;font-size:14px;color:#c3cbc5">{escape(whole)}</p>\n'
        '<table role="presentation" cellpadding="0" cellspacing="6" border="0" '
        f'style="margin-left:-6px"><tr>{boxes}</tr></table>\n'
        f'<p style="margin:10px 0 0;font-size:14px;color:#c3cbc5">{escape(validity)}</p>\n'
    )
    numbered = "".join(
        f'<tr><td valign="top" style="padding:0 14px 12px 0"><div style="width:28px;'
        f"height:28px;line-height:28px;border-radius:14px;background:{_LIME};"
        f'text-align:center;font-size:13px;font-weight:800">{number}</div></td>'
        f'<td style="padding:2px 0 12px;font-size:15px;line-height:1.6">{escape(step)}</td></tr>'
        for number, step in enumerate(steps, 1)
    )
    html = (
        _paragraphs(intro)
        + '<table role="presentation" cellpadding="0" cellspacing="0" border="0" '
        f'style="margin:0 0 14px">{numbered}</table>\n'
        + f'<p style="margin:0;background:{_IVORY};border-radius:14px;padding:16px 18px;'
        f'font-size:14px;line-height:1.65;color:{_MUTED}">{escape(closing)}</p>\n'
    )
    listed = "\n".join(f"{number}. {step}" for number, step in enumerate(steps, 1))
    text = f"{whole}\n{validity}\n\n{intro}\n\n{listed}"
    return _page(to, subject, name, heading, why, text, html, closing, hero)


def _page(
    to: str,
    subject: str,
    name: str,
    heading: str,
    why: str,
    text: str,
    content: str,
    closing: str,
    hero: str = "",
) -> OutgoingEmail:
    """The frame of every email: brand and title on a dark top, the message, a quiet footer."""
    name = one_line(name)
    greeting = f"Hello {name}," if name else "Hello,"
    brand = (
        '<p style="margin:0 0 24px;color:#ffffff;font-size:17px;font-weight:800;'
        'letter-spacing:1px">SO-CALLED&nbsp; '
        f'<span style="background:{_LIME};color:{_INK};border-radius:999px;padding:3px 11px;'
        'font-size:12px;letter-spacing:0">PRO</span></p>\n'
    )
    html = (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{escape(subject)}</title>\n<style>{_PHONE}</style>\n</head>\n"
        f'<body style="margin:0;padding:0;background:{_IVORY};color:{_INK};{_FONT}">\n'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">'
        '<tr><td class="outer" align="center" style="padding:32px 12px">\n'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        'style="max-width:600px;text-align:left">\n'
        f'<tr><td class="pad" style="background:{_INK};border-radius:22px 22px 0 0;'
        f'padding:30px 44px 34px">\n{brand}'
        '<h1 class="title" style="margin:0;color:#ffffff;font-size:30px;line-height:1.2">'
        f"{escape(heading)}</h1>\n{hero}</td></tr>\n"
        f'<tr><td class="pad" style="background:#ffffff;border:1px solid {_LINE};'
        'border-top:0;padding:34px 44px;font-size:16px;line-height:1.7">\n'
        f'<p style="margin:0 0 16px">{escape(greeting)}</p>\n{content}</td></tr>\n'
        f'<tr><td class="pad" style="background:#fbfbf8;border:1px solid {_LINE};border-top:0;'
        f"border-radius:0 0 22px 22px;padding:20px 44px;font-size:13px;line-height:1.6;"
        f'color:{_MUTED}"><strong style="color:{_INK}">{BRAND}</strong><br>{escape(why)}'
        "</td></tr>\n</table>\n</td></tr></table>\n</body>\n</html>\n"
    )
    return OutgoingEmail(
        to=to,
        subject=subject,
        text=f"{greeting}\n\n{text}\n\n{closing}\n\n{BRAND}\n",
        html=html,
    )


def _quiet(text: str) -> str:
    return f'<p style="margin:0;font-size:14px;color:{_MUTED}">{escape(text)}</p>\n'


def _rows(details: Sequence[tuple[str, str]]) -> str:
    cell = f"padding:13px 0;border-bottom:1px solid {_LINE};font-size:15px"
    rows = "".join(
        f'<tr><td valign="top" style="{cell};color:{_MUTED}">{escape(label)}</td>'
        f'<td align="right" style="{cell};font-weight:700">{escape(value)}</td></tr>'
        for label, value in details
    )
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        f'style="margin:0 0 20px">{rows}</table>\n'
    )


def _paragraphs(text: str) -> str:
    """HTML for a body: blank lines start a paragraph, single line breaks stay line breaks."""
    return "".join(
        '<p style="margin:0 0 20px">'
        + "<br>\n".join(escape(line) for line in block.split("\n"))
        + "</p>\n"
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
