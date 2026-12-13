from pathlib import Path

import pytest

from app.core.config import (
    REQUIRED_IN_PRODUCTION,
    ConfigurationError,
    Environment,
    Settings,
)

SECRETS = {name: f"value-of-{name}" for name in REQUIRED_IN_PRODUCTION}


def test_an_unset_environment_is_production_and_needs_every_secret():
    with pytest.raises(ConfigurationError) as caught:
        Settings.from_env({})
    assert all(name in str(caught.value) for name in REQUIRED_IN_PRODUCTION)


@pytest.mark.parametrize("missing", REQUIRED_IN_PRODUCTION)
def test_production_fails_to_start_without_a_required_secret(missing):
    env = {"APP_ENV": "production", **SECRETS, missing: "   "}
    with pytest.raises(ConfigurationError) as caught:
        Settings.from_env(env)
    assert missing in str(caught.value)
    assert "value-of-" not in str(caught.value)


def test_values_are_read_from_the_environment():
    settings = Settings.from_env({"APP_ENV": "Production", "LOG_LEVEL": "debug", **SECRETS})
    assert settings.environment is Environment.PRODUCTION
    assert settings.log_level == "DEBUG"
    assert settings.database_url == "value-of-DATABASE_URL"
    assert settings.rate_limit_hmac_key == "value-of-RATE_LIMIT_HMAC_KEY"


def test_development_starts_without_secrets():
    settings = Settings.from_env({"APP_ENV": "development"})
    assert settings.database_url is None
    assert settings.log_level == "INFO"


def test_secrets_are_not_in_the_representation():
    settings = Settings.from_env({"APP_ENV": "production", **SECRETS})
    assert "value-of-" not in repr(settings)


@pytest.mark.parametrize(
    "env", [{"APP_ENV": "staging"}, {"APP_ENV": "test", "LOG_LEVEL": "loud"}]
)
def test_unknown_values_are_refused(env):
    with pytest.raises(ConfigurationError):
        Settings.from_env(env)


def test_env_example_lists_names_only_and_covers_the_settings():
    example = Path(__file__).parents[2] / ".env.example"
    lines = [
        line for line in example.read_text().splitlines() if line and not line.startswith("#")
    ]
    assert all(line.endswith("=") for line in lines), "a value is present"
    names = {line.removesuffix("=") for line in lines}
    assert {"APP_ENV", "LOG_LEVEL", *REQUIRED_IN_PRODUCTION} <= names
