"""Writes each message to a folder, for development and tests. The files hold live links."""

import logging
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from app.integrations.mail.sender import OutgoingEmail, SendError, to_mime

MAIL_DIR = Path(__file__).resolve().parents[3] / ".mail"  # backend/.mail, ignored by Git

logger = logging.getLogger(__name__)


class FileEmailSender:
    def __init__(self, sender: str, directory: Path = MAIL_DIR) -> None:
        self._sender = sender
        self._directory = directory

    def send(self, message: OutgoingEmail) -> None:
        content = to_mime(message, self._sender).as_bytes()
        name = f"{datetime.now(UTC):%Y%m%dT%H%M%S%f}-{uuid4().hex[:8]}.eml"
        try:
            self._directory.mkdir(parents=True, exist_ok=True)
            (self._directory / name).write_bytes(content)
        except OSError:
            raise SendError("mail_folder_unwritable") from None
        logger.info("email written to file %s", name)
