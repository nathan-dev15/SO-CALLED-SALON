import pytest

from app.core.config import ConfigurationError
from app.integrations.mail.file_sender import FileEmailSender
from app.integrations.mail.smtp_sender import SmtpEmailSender, SmtpSecurity
from app.jobs.settings import SenderKind, WorkerSettings, build_sender

FILE = {
    "APP_ENV": "development",
    "EMAIL_SENDER": "file",
    "EMAIL_FROM": "no-reply@salon.example",
    "WEB_BASE_URL": "http://localhost:3000/",
    "WORKER_DATABASE_URL": "postgresql+psycopg://worker:db-secret@localhost/x",
}
SMTP = {
    **FILE,
    "APP_ENV": "production",
    "EMAIL_SENDER": "smtp",
    "WEB_BASE_URL": "https://salon.example",
    "SMTP_HOST": "smtp.example",
    "SMTP_USERNAME": "smtp-user",
    "SMTP_PASSWORD": "smtp-secret",
}


def refused(env) -> str:
    with pytest.raises(ConfigurationError) as caught:
        WorkerSettings.from_env(env)
    message = str(caught.value)
    assert "secret" not in message
    return message


def test_development_with_the_file_sender():
    settings = WorkerSettings.from_env(FILE)
    assert settings.sender is SenderKind.FILE
    assert settings.web_base_url == "http://localhost:3000"
    assert isinstance(build_sender(settings), FileEmailSender)


def test_smtp_uses_starttls_on_587_by_default():
    settings = WorkerSettings.from_env(SMTP)
    assert (settings.smtp_port, settings.smtp_security) == (587, SmtpSecurity.STARTTLS)
    assert isinstance(build_sender(settings), SmtpEmailSender)
    assert WorkerSettings.from_env({**SMTP, "SMTP_SECURITY": "TLS"}).smtp_port == 465


@pytest.mark.parametrize(
    "name", ["EMAIL_SENDER", "EMAIL_FROM", "WEB_BASE_URL", "WORKER_DATABASE_URL", "SMTP_HOST"]
)
def test_a_missing_setting_is_named(name):
    assert name in refused({**SMTP, name: "  "})


@pytest.mark.parametrize("environment", ["production", ""])
def test_the_file_sender_is_refused_outside_development_and_test(environment):
    env = {**FILE, "APP_ENV": environment, "WEB_BASE_URL": "https://salon.example"}
    assert "EMAIL_SENDER=file" in refused(env)


def test_the_file_sender_is_allowed_in_test():
    env = {**FILE, "APP_ENV": "test", "WEB_BASE_URL": "https://salon.example"}
    assert WorkerSettings.from_env(env).sender is SenderKind.FILE


@pytest.mark.parametrize(
    "url",
    [
        "salon.example",
        "ftp://salon.example",
        "http://salon.example",
        "https://",
        "https://user@salon.example",
        "https://salon.example?a=1",
        "https://salon.example#x",
        "https://salon.example:abc",
        "https://salon example",
    ],
)
def test_a_bad_web_address_is_refused_in_production(url):
    assert "WEB_BASE_URL" in refused({**SMTP, "WEB_BASE_URL": url})


@pytest.mark.parametrize(
    "changes",
    [
        {"APP_ENV": "staging"},
        {"LOG_LEVEL": "loud"},
        {"EMAIL_SENDER": "pigeon"},
        {"EMAIL_FROM": "nobody"},
        {"EMAIL_FROM": "a@example.com\nBcc: b@example.com"},
        {"SMTP_PORT": "0"},
        {"SMTP_PORT": "smtp"},
        {"SMTP_SECURITY": "none"},
        {"SMTP_PASSWORD": ""},
        {"SMTP_USERNAME": ""},
        {"APP_ENV": "development", "SMTP_SECURITY": "none"},  # with a password
    ],
)
def test_bad_values_are_refused(changes):
    refused({**SMTP, **changes})


def test_a_local_catcher_is_allowed_in_development():
    env = {**SMTP, "APP_ENV": "development", "SMTP_SECURITY": "none", "SMTP_PORT": "1025"}
    del env["SMTP_USERNAME"], env["SMTP_PASSWORD"]
    assert WorkerSettings.from_env(env).smtp_security is SmtpSecurity.NONE


def test_secrets_are_not_in_the_representation():
    shown = repr(WorkerSettings.from_env(SMTP))
    assert "secret" not in shown and "smtp-user" not in shown


# The built-in Brevo server: development only, and never without its key.
DEV_SMTP = {**FILE, "EMAIL_SENDER": "smtp", "SMTP_PASSWORD": "smtp-secret"}


def test_development_uses_the_built_in_smtp_server_with_the_key_from_the_environment():
    settings = WorkerSettings.from_env(DEV_SMTP)
    assert (settings.smtp_host, settings.smtp_port) == ("smtp-relay.brevo.com", 587)
    assert settings.smtp_security is SmtpSecurity.STARTTLS
    assert settings.smtp_username == "cb0b60001@smtp-brevo.com"
    assert "smtp-secret" not in repr(settings)


def test_the_built_in_server_needs_its_key():
    env = {key: value for key, value in DEV_SMTP.items() if key != "SMTP_PASSWORD"}
    assert "SMTP_PASSWORD" in refused(env)


def test_a_server_named_in_development_replaces_the_built_in_one_entirely():
    settings = WorkerSettings.from_env(
        {**FILE, "EMAIL_SENDER": "smtp", "SMTP_HOST": "localhost", "SMTP_SECURITY": "none"}
    )
    assert (settings.smtp_host, settings.smtp_port, settings.smtp_username) == (
        "localhost", 25, None,
    )


@pytest.mark.parametrize("environment", ["production", "test", ""])
def test_the_built_in_server_is_never_used_outside_development(environment):
    env = {**SMTP, "APP_ENV": environment, "SMTP_HOST": ""}
    assert "SMTP_HOST" in refused(env)
