"""The three booking mails read well for a customer: local time, no dead link, safe markup."""

import pytest

from app.integrations.mail import templates

# The snapshot keeps times in UTC (booking/service.py): 04:30 UTC is 10:00 in India.
SNAPSHOT = {
    "starts_at": "2026-12-20T04:30:00+00:00",
    "ends_at": "2026-12-20T05:30:00+00:00",
    "services": ["Haircut", "Beard trim"],
    "total": "500.00",
}
RESCHEDULED = SNAPSHOT | {"previous_starts_at": "2026-12-19T04:30:00+00:00"}

BUILDERS = {
    "confirmed": (templates.booking_confirmed, SNAPSHOT),
    "rescheduled": (templates.booking_rescheduled, RESCHEDULED),
    "cancelled": (templates.booking_cancelled, SNAPSHOT),
}


def build(kind, *, snapshot=None, salon="Glow", name="Asha"):
    builder, default = BUILDERS[kind]
    return builder(to="asha@example.com", name=name, salon_name=salon, snapshot=snapshot or default)


@pytest.mark.parametrize("kind", BUILDERS)
def test_a_booking_mail_has_no_link_and_no_empty_action(kind):
    mail = build(kind)
    assert "http" not in mail.text
    assert "<a " not in mail.html and 'href=""' not in mail.html
    # The old mails had a line for a link with nothing after it.
    assert "View your booking" not in mail.text and "Book again" not in mail.text
    assert "\n\n\n" not in mail.text


def test_a_confirmation_shows_india_time_not_utc():
    mail = build("confirmed")
    assert "When: Sun 20 Dec 2026, 10:00 AM IST" in mail.text
    assert "04:30" not in mail.text and "+00:00" not in mail.text
    assert "Service: Haircut, Beard trim" in mail.text and "Total: 500.00" in mail.text


def test_a_reschedule_names_the_new_and_the_old_time_in_india_time():
    mail = build("rescheduled")
    assert "New time: Sun 20 Dec 2026, 10:00 AM IST" in mail.text
    assert "Previous time: Sat 19 Dec 2026, 10:00 AM IST" in mail.text


def test_a_reschedule_without_a_previous_time_has_no_empty_line_for_it():
    mail = build("rescheduled", snapshot=SNAPSHOT)
    assert "Previous time" not in mail.text


def test_a_cancellation_names_the_time_it_was_booked_for():
    assert "Was scheduled for: Sun 20 Dec 2026, 10:00 AM IST" in build("cancelled").text


@pytest.mark.parametrize(
    ("stored", "shown"),
    [
        ("2026-12-20T10:00:00+05:30", "Sun 20 Dec 2026, 10:00 AM IST"),  # already local
        ("2026-12-20T09:30:00+00:00", "Sun 20 Dec 2026, 3:00 PM IST"),
        ("2026-12-19T18:30:00+00:00", "Sun 20 Dec 2026, 12:00 AM IST"),  # midnight, next day
        ("2026-12-20T06:30:00+00:00", "Sun 20 Dec 2026, 12:00 PM IST"),  # noon
        ("2026-12-20T04:30:00Z", "Sun 20 Dec 2026, 10:00 AM IST"),
        ("2026-12-20T04:30:00", "Sun 20 Dec 2026, 10:00 AM IST"),  # no zone is read as UTC
    ],
)
def test_times_are_converted_to_india_time(stored, shown):
    mail = build("confirmed", snapshot=SNAPSHOT | {"starts_at": stored})
    assert f"When: {shown}" in mail.text


@pytest.mark.parametrize("stored", ["", "soon", "20/12/2026 10am"])
def test_a_time_that_cannot_be_read_is_shown_as_it_is_not_dropped(stored):
    mail = build("confirmed", snapshot=SNAPSHOT | {"starts_at": stored})
    assert f"When: {stored}\n" in mail.text


def test_the_html_keeps_each_detail_on_its_own_line():
    html = build("confirmed").html
    details = (
        "Service: Haircut, Beard trim<br>\n"
        "When: Sun 20 Dec 2026, 10:00 AM IST<br>\n"
        "Total: 500.00"
    )
    assert details in html
    assert html.count("<p>") == 4  # greeting, intro, details, closing


@pytest.mark.parametrize("kind", BUILDERS)
def test_names_typed_by_people_are_escaped_and_cannot_add_headers(kind):
    mail = build(
        kind,
        salon="<b>Glow</b>\nBcc: x@evil.test",
        name="<script>alert(1)</script>",
        snapshot=(RESCHEDULED if kind == "rescheduled" else SNAPSHOT)
        | {"services": ["<i>Cut</i>"]},
    )
    assert "<b>" not in mail.html and "<script>" not in mail.html and "<i>" not in mail.html
    assert "&lt;i&gt;Cut&lt;/i&gt;" in mail.html
    assert "\n" not in mail.subject and "\r" not in mail.subject
