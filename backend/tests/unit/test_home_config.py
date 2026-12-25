"""`GET /public/home-config`: the Super-Admin home-page config, read without a session.

No database: the settings read is replaced. The public route carries no auth, so there is no
401 or 403 to assert; the access case here is that it answers with no session at all, and 503
when the service is absent.
"""

from contextlib import contextmanager
from types import SimpleNamespace as Found

from fastapi.testclient import TestClient

from app.api.services import Services
from app.db.roles import DbRole
from app.modules.home import repository
from app.modules.home.service import HomeConfig


class _Database:
    """Records the role of each transaction and hands back a throwaway session."""

    def __init__(self):
        self.roles = []

    @contextmanager
    def transaction(self, role=None, scope=None):
        self.roles.append(role)
        yield object()


def _with_home(app, database):
    app.state.services = Services(app.state.settings, home=HomeConfig(database))


def test_the_config_is_read_as_salon_public_without_a_session(app, monkeypatch):
    database = _Database()
    monkeypatch.setattr(repository, "home_settings", lambda s: Found(home_snow_enabled=True))
    _with_home(app, database)

    response = TestClient(app).get("/public/home-config")

    assert response.status_code == 200
    assert response.json() == {"snow_enabled": True}
    assert response.headers["Cache-Control"] == "public, max-age=60"
    assert database.roles == [DbRole.PUBLIC]


def test_the_toggle_reflects_the_stored_value(app, monkeypatch):
    monkeypatch.setattr(repository, "home_settings", lambda s: Found(home_snow_enabled=False))
    _with_home(app, _Database())
    assert TestClient(app).get("/public/home-config").json() == {"snow_enabled": False}


def test_a_missing_settings_row_falls_back_to_the_default(app, monkeypatch):
    monkeypatch.setattr(repository, "home_settings", lambda s: None)
    _with_home(app, _Database())
    assert TestClient(app).get("/public/home-config").json() == {"snow_enabled": True}


def test_without_a_configured_service_the_route_is_unavailable(client):
    assert client.get("/public/home-config").status_code == 503
