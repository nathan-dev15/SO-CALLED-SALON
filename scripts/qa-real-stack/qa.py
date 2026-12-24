"""Helpers for the real-stack QA specs. Run through the stack's job runner or by the Playwright specs, so the
settings are in the environment (POSTGRES_*, QA_ADMIN_TOTP_URI, QA_MAIL_DIR). They print only what a test needs.

    qa.py totp                         six-digit code of the platform Super Admin
    qa.py sql "<statement>"            run on the administrator connection; prints rows as JSON
    qa.py mails <recipient>            list the messages written for a recipient (subject, kind of link)
    qa.py mail <recipient> <subject-part>   the newest matching message as JSON: subject, text, html, links
    qa.py link <recipient> <subject-part>   only the first link of the newest matching message
    qa.py outbox                       the messaging.email_outbox rows (kind, status, attempts, no tokens)
"""

import json
import os
import re
import sys
from datetime import date, datetime
from decimal import Decimal
from email import policy
from email.parser import BytesParser
from pathlib import Path
from uuid import UUID


def connect():
    import psycopg

    return psycopg.connect(
        host="127.0.0.1",
        port=int(os.environ["POSTGRES_PORT"]),
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        dbname="socalled_qa",
        autocommit=True,
    )


def jsonable(value):
    if isinstance(value, (UUID, Decimal, datetime, date)):
        return str(value)
    if isinstance(value, (bytes, memoryview)):
        return "<bytes>"
    return value


def messages(recipient: str):
    parser = BytesParser(policy=policy.default)
    directory = Path(os.environ["QA_MAIL_DIR"])
    found = []
    for path in sorted(directory.glob("*.eml")):
        try:
            message = parser.parsebytes(path.read_bytes())
        except OSError:
            continue
        if recipient.lower() in str(message["To"]).lower():
            found.append(message)
    return found


def body(message, kind: str) -> str:
    part = message.get_body(preferencelist=(kind,))
    return part.get_content() if part is not None else ""


def describe(message) -> dict:
    text, html = body(message, "plain"), body(message, "html")
    links = re.findall(r"https?://[^\s<>\"')]+", text)
    return {
        "subject": str(message["Subject"]),
        "to": str(message["To"]),
        "text": text,
        "html": html,
        "links": links,
        "empty_href": 'href=""' in html or "href=''" in html,
    }


def newest(recipient: str, part: str):
    matching = [m for m in messages(recipient) if part.lower() in str(m["Subject"]).lower()]
    return matching[-1] if matching else None


def main(argv: list[str]) -> int:
    match argv:
        case ["totp"]:
            import pyotp

            totp = pyotp.parse_uri(os.environ["QA_ADMIN_TOTP_URI"])
            print(totp.now())
        case ["sql", statement]:
            with connect() as connection:
                cursor = connection.execute(statement)
                if cursor.description:
                    names = [c.name for c in cursor.description]
                    rows = [dict(zip(names, map(jsonable, row), strict=True)) for row in cursor.fetchall()]
                    print(json.dumps(rows, default=str))
                else:
                    print(json.dumps({"rowcount": cursor.rowcount}))
        case ["mails", recipient]:
            print(json.dumps([str(m["Subject"]) for m in messages(recipient)]))
        case ["mail", recipient, part]:
            message = newest(recipient, part)
            print(json.dumps(describe(message) if message else None))
        case ["link", recipient, part]:
            message = newest(recipient, part)
            links = describe(message)["links"] if message else []
            print(links[0] if links else "")
        case ["outbox"]:
            with connect() as connection:
                rows = connection.execute(
                    "SELECT kind, status, attempts, tenant_id IS NOT NULL AS has_tenant,"
                    " appointment_id IS NOT NULL AS has_appointment, created_at"
                    " FROM messaging.email_outbox ORDER BY created_at"
                ).fetchall()
            print(json.dumps([[jsonable(v) for v in row] for row in rows], default=str))
        case _:
            print(__doc__)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
