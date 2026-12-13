"""Reads `backend/.env` for the command line tools and tests. The API never uses it."""

import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


def read_env_file(path: Path = ENV_FILE) -> dict[str, str]:
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            name, _, value = line.partition("=")
            values[name.strip()] = value.strip()
    return values


def load_env(path: Path = ENV_FILE) -> dict[str, str]:
    """The environment, completed from the file. Real variables win; `os.environ` is unchanged."""
    return {**read_env_file(path), **os.environ}
