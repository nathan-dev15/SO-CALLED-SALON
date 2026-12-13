"""Writes ./.env for `docker compose` with random values. An existing file is left alone."""

import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    target = ROOT / ".env"
    if target.exists():
        print(".env already exists; nothing changed")
        return 0
    lines = []
    for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        if line.endswith("=") and not line.startswith("#"):
            # Hex is safe inside a database URL and is the format ADMIN_ENTRY_TOKEN requires.
            # The encryption key must decode (base64url) to exactly 32 bytes.
            mfa = line == "MFA_ENCRYPTION_KEY="
            line += secrets.token_urlsafe(32) if mfa else secrets.token_hex(32)
        lines.append(line)
    # "x" refuses to overwrite a file created since the check above.
    with target.open("x", encoding="utf-8", newline="\n") as file:
        file.write("\n".join(lines) + "\n")
    print("Wrote .env. Keep it out of git.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
