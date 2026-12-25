"""`GET /public/home-config`: the Super-Admin home-page config, read without a session.

No database: the settings read is replaced, and a fake uploads service stands in for the
banner resolution. The public route carries no auth, so there is no 401 or 403 to assert;
the access case here is that it answers with no session at all, and 503 when the service is
absent.
"""

from contextlib import contextmanager
from types import SimpleNamespace as Found
from uuid import uuid4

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


class _Uploads:
    """Stands in for the uploads service's public image resolver."""

    def __init__(self, url=None):
        self.url = url
        self.asked = []

    def public_image_url(self, upload_id):
        self.asked.append(upload_id)
        return self.url


def _row(**changes):
    values = {
        "home_snow_enabled": True,
        "home_theme_accent": "#d9f76e",
        "home_hero_style": "light",
        "home_promo_banner_upload_id": None,
    }
    return Found(**values | changes)


def _serve(app, monkeypatch, row, uploads=None, database=None):
    database = database or _Database()
    monkeypatch.setattr(repository, "home_settings", lambda s: row)
    app.state.services = Services(app.state.settings, home=HomeConfig(database, uploads))
    return database


def test_the_config_is_read_as_salon_public_without_a_session(app, monkeypatch):
    database = _serve(app, monkeypatch, _row())

    response = TestClient(app).get("/public/home-config")

    assert response.status_code == 200
    assert response.json() == {
        "snow_enabled": True,
        "theme": {"accent": "#d9f76e", "hero_style": "light"},
        "promo_banner_url": None,
    }
    assert response.headers["Cache-Control"] == "public, max-age=60"
    assert database.roles == [DbRole.PUBLIC]


def test_the_theme_and_snow_reflect_the_stored_values(app, monkeypatch):
    _serve(app, monkeypatch, _row(home_snow_enabled=False, home_theme_accent="#abc",
                                  home_hero_style="dark"))
    body = TestClient(app).get("/public/home-config").json()
    assert body["snow_enabled"] is False
    assert body["theme"] == {"accent": "#abc", "hero_style": "dark"}


def test_a_set_banner_is_resolved_to_its_public_url(app, monkeypatch):
    banner = uuid4()
    uploads = _Uploads(url="https://cdn.example/SCPRO/x/images/y.png")
    _serve(app, monkeypatch, _row(home_promo_banner_upload_id=banner), uploads)
    body = TestClient(app).get("/public/home-config").json()
    assert body["promo_banner_url"] == "https://cdn.example/SCPRO/x/images/y.png"
    assert uploads.asked == [banner]


def test_an_unresolvable_banner_is_null_not_an_error(app, monkeypatch):
    # The uploads service returns None for a missing, unready or non-image id.
    uploads = _Uploads(url=None)
    _serve(app, monkeypatch, _row(home_promo_banner_upload_id=uuid4()), uploads)
    assert TestClient(app).get("/public/home-config").json()["promo_banner_url"] is None


def test_a_missing_settings_row_falls_back_to_the_defaults(app, monkeypatch):
    _serve(app, monkeypatch, None, _Uploads())
    assert TestClient(app).get("/public/home-config").json() == {
        "snow_enabled": True,
        "theme": {"accent": "#d9f76e", "hero_style": "light"},
        "promo_banner_url": None,
    }


def test_without_a_configured_service_the_route_is_unavailable(client):
    assert client.get("/public/home-config").status_code == 503
