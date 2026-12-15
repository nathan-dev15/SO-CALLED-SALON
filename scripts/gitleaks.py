"""Scan the whole git history for secrets with a pinned, checksum-verified Gitleaks (MIT).

Usage, from anywhere in the repository: python scripts/gitleaks.py
The binary is downloaded once into .tools/ (git-ignored); nothing is installed globally.
Only rule, file, line and commit are printed. Exit code 1 means there are findings.
"""

import hashlib
import io
import json
import platform
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

VERSION = "8.30.1"
RELEASE = f"https://github.com/gitleaks/gitleaks/releases/download/v{VERSION}"
ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / ".tools" / f"gitleaks-{VERSION}"


def install() -> Path:
    windows = platform.system() == "Windows"
    binary = FOLDER / ("gitleaks.exe" if windows else "gitleaks")
    if binary.exists():
        return binary
    arch = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
    suffix = "zip" if windows else "tar.gz"
    name = f"gitleaks_{VERSION}_{platform.system().lower()}_{arch}.{suffix}"

    def fetch(asset: str) -> bytes:
        with urllib.request.urlopen(f"{RELEASE}/{asset}", timeout=120) as response:
            return response.read()

    published = dict(
        reversed(line.split())
        for line in fetch(f"gitleaks_{VERSION}_checksums.txt").decode().splitlines()
    )
    archive = fetch(name)
    if hashlib.sha256(archive).hexdigest() != published.get(name):
        sys.exit(f"Checksum mismatch for {name}; nothing was installed.")

    # Only the binary is taken out of the archive.
    if windows:
        content = zipfile.ZipFile(io.BytesIO(archive)).read(binary.name)
    else:
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            content = tar.extractfile(binary.name).read()
    FOLDER.mkdir(parents=True, exist_ok=True)
    binary.write_bytes(content)
    binary.chmod(0o755)
    print(f"Installed {name} (sha256 verified) in {FOLDER}")
    return binary


def main() -> int:
    binary = install()
    with tempfile.TemporaryDirectory() as scratch:
        report = Path(scratch) / "report.json"
        result = subprocess.run(
            [binary, "git", "--redact", "--no-banner", "--log-opts=--all --diff-merges=separate"]
            + ["--report-format=json", f"--report-path={report}", ROOT],
        )
        if not report.exists():
            return result.returncode or 2
        findings = json.loads(report.read_text(encoding="utf-8"))
    for f in findings:
        print(f"{f['RuleID']}  {f['File']}:{f['StartLine']}  {f['Commit'][:10]}")
    print(f"{len(findings)} finding(s)")
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
