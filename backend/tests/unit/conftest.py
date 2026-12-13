import json
import logging

import pytest
from fastapi.testclient import TestClient

from app.core.config import Environment, Settings
from app.core.logging import JsonFormatter
from app.main import create_app


@pytest.fixture
def app():
    return create_app(Settings(environment=Environment.TEST))


@pytest.fixture
def client(app):
    return TestClient(app)


class _Lines(logging.Handler):
    def __init__(self):
        super().__init__()
        self.setFormatter(JsonFormatter())
        self.raw: list[str] = []

    def emit(self, record):
        self.raw.append(self.format(record))

    def entries(self, logger: str) -> list[dict]:
        return [e for e in map(json.loads, self.raw) if e["logger"] == logger]


@pytest.fixture
def log_lines(app):
    """Everything logged, formatted as in production. Depends on `app`, which configures logging."""
    handler = _Lines()
    logging.getLogger().addHandler(handler)
    yield handler
    logging.getLogger().removeHandler(handler)
