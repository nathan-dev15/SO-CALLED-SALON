from datetime import timedelta

from app.integrations.mail import templates

URL = "https://salon.example/invitation/accept#token=abc-_123"


def invitation(**changes):
    values = {
        "to": "asha@example.com",
        "name": "Asha",
        "salon_name": "Glow & Co",
        "url": URL,
        "valid_for": timedelta(hours=72),
        **changes,
    }
    return templates.invitation(**values)


def test_links_carry_the_token_in_the_fragment():
    assert (
        templates.link("https://salon.example/", templates.INVITATION_PATH, "t0k")
        == "https://salon.example/invitation/accept#token=t0k"
    )
    assert (
        templates.link("https://salon.example", templates.PASSWORD_RESET_PATH, "t0k")
        == "https://salon.example/password/reset#token=t0k"
    )
    assert (
        templates.link("https://salon.example", templates.EMAIL_VERIFICATION_PATH, "t0k")
        == "https://salon.example/verify-email#token=t0k"
    )


def test_an_invitation_has_the_link_the_salon_and_the_lifetime():
    message = invitation()
    assert message.to == "asha@example.com"
    assert message.subject == "Your invitation to Glow & Co"
    assert f"\n{URL}\n" in message.text
    assert "Hello Asha," in message.text
    assert "72 hours" in message.text
    assert f'href="{URL}"' in message.html


def test_a_password_reset_states_its_lifetime():
    message = templates.password_reset(
        to="asha@example.com", name="Asha", url=URL, valid_for=timedelta(minutes=30)
    )
    assert message.subject == "Reset your password"
    assert "30 minutes" in message.text
    assert URL in message.text and f'href="{URL}"' in message.html


def test_an_email_verification_states_its_lifetime():
    url = "https://salon.example/verify-email#token=abc-_123"
    message = templates.email_verification(
        to="asha@example.com", name="Asha", url=url, valid_for=timedelta(hours=24)
    )
    assert message.subject == "Verify your email"
    assert "24 hours" in message.text
    assert url in message.text and f'href="{url}"' in message.html


def test_names_are_escaped_in_html():
    message = invitation(name="<b>x</b>", salon_name='"><script>alert(1)</script>')
    assert "<script>" not in message.html
    assert "<b>x</b>" not in message.html
    assert "&lt;script&gt;" in message.html


def test_names_cannot_add_lines_or_control_characters():
    message = invitation(
        name="Asha\r\nBcc: other@example.com", salon_name="Glow\nX-Evil: 1\x00\x1b"
    )
    assert message.subject == "Your invitation to Glow X-Evil: 1"
    assert "\r" not in message.text
    assert "Hello Asha Bcc: other@example.com,\n" in message.text


def test_missing_names_still_read_well():
    message = invitation(name="  ", salon_name=None)
    assert message.subject == "Your invitation to a salon"
    assert message.text.startswith("Hello,\n")


def test_the_representation_holds_no_personal_data_or_link():
    shown = repr(invitation())
    assert "asha" not in shown.lower() and "token" not in shown
