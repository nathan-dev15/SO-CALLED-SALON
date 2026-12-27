"""The one design every email shares: brand, phone support and the code boxes."""

import re
from datetime import timedelta

import pytest

from app.integrations.mail import templates

WHO = {"to": "asha@example.com", "name": "Asha"}
URL = "https://salon.example/x#token=abc"
SNAPSHOT = {"starts_at": "2026-12-20T04:30:00+00:00", "services": ["Cut <x>"], "total": "500.00"}
BOOKING = {**WHO, "salon_name": "Glow", "snapshot": SNAPSHOT}
EVERY = {
    "invitation": lambda: templates.invitation(
        **WHO, salon_name="Glow", url=URL, valid_for=timedelta(hours=72)
    ),
    "password_reset": lambda: templates.password_reset(
        **WHO, url=URL, valid_for=timedelta(minutes=30)
    ),
    "email_verification": lambda: templates.email_verification(
        **WHO, url=URL, valid_for=timedelta(hours=24)
    ),
    "account_exists": lambda: templates.account_exists(**WHO),
    "owner_email_code": lambda: templates.owner_email_code(
        **WHO, code="012345", valid_for=timedelta(minutes=10)
    ),
    "salon_approved": lambda: templates.salon_approved(**WHO, salon_name="Glow"),
    "salon_rejected": lambda: templates.salon_rejected(**WHO, salon_name="Glow"),
    "booking_confirmed": lambda: templates.booking_confirmed(**BOOKING),
    "booking_rescheduled": lambda: templates.booking_rescheduled(**BOOKING),
    "booking_cancelled": lambda: templates.booking_cancelled(**BOOKING),
}
LINKED = ("invitation", "password_reset", "email_verification")


def tiles(html: str) -> str:
    return "".join(re.findall(r'class="digit"[^>]*>(\d)<', html))


@pytest.mark.parametrize("kind", EVERY)
def test_every_email_wears_the_same_brand_and_fits_a_phone(kind):
    mail = EVERY[kind]()
    assert 'name="viewport"' in mail.html and "@media (max-width: 480px)" in mail.html
    assert "SO-CALLED" in mail.html and ">PRO<" in mail.html
    assert "SO-CALLED SALON" not in mail.subject + mail.text + mail.html
    assert "<h1" in mail.html
    # Nothing is fetched when the email is opened.
    assert "<img" not in mail.html and "<script" not in mail.html and "url(" not in mail.html
    assert mail.html.count("<a ") == (1 if kind in LINKED else 0)


def test_the_code_is_shown_in_six_boxes_and_written_once_whole():
    mail = EVERY["owner_email_code"]()
    assert tiles(mail.html) == "012345"
    assert "Your code is 012345" in mail.html and "Your code is 012345" in mail.text
    assert "temporary password" in mail.html and "temporary password" in mail.text
    assert mail.subject == "Your SO-CALLED PRO verification code"


@pytest.mark.parametrize("kind", [k for k in EVERY if k != "owner_email_code"])
def test_only_the_code_email_has_boxes(kind):
    assert tiles(EVERY[kind]().html) == ""


def test_booking_details_are_rows_with_escaped_values():
    mail = EVERY["booking_confirmed"]()
    assert re.search(r">Service</td>\s*<td[^>]*>Cut &lt;x&gt;</td>", mail.html)
    assert "Service: Cut <x>" in mail.text


def test_the_code_email_states_the_lifetime_it_was_given():
    mail = templates.owner_email_code(**WHO, code="012345", valid_for=timedelta(minutes=15))
    assert "Valid for 15 minutes" in mail.text and "Valid for 15 minutes" in mail.html
    assert "10 minutes" not in mail.text + mail.html
