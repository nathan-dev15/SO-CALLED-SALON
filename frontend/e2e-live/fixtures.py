"""Return local QA fixture data to the Playwright process without logging it."""

import os
import re
import sys
from email import policy
from email.parser import BytesParser
from pathlib import Path


def invitation(directory: Path, recipient: str) -> str:
    parser = BytesParser(policy=policy.default)
    for path in sorted(directory.glob("*.eml"), reverse=True):
        try:
            message = parser.parsebytes(path.read_bytes())
        except FileNotFoundError:
            continue
        if message["To"] != recipient:
            continue
        body = message.get_body(preferencelist=("plain",))
        if body is not None:
            for line in body.get_content().splitlines():
                if re.fullmatch(r"https?://\S+/invitation/accept#token=[A-Za-z0-9_-]{43}", line):
                    return line
    return ""


def main() -> int:
    match sys.argv[1:]:
        case ["invitation", directory, recipient]:
            print(invitation(Path(directory), recipient))
        case ["totp"]:
            import pyotp

            authenticator = pyotp.parse_uri(os.environ["S3_LIVE_ADMIN_TOTP_URI"])
            if not isinstance(authenticator, pyotp.TOTP):
                return 1
            print(authenticator.now())
        case _:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
