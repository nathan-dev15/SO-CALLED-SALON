"""Real-stack QA harness: a throw-away PostgreSQL, the real API, the email and cleanup workers, and the
real web and admin apps (next dev). Nothing here touches Supabase or any remote database.

    python scripts/qa-real-stack/stack.py --state-dir <folder outside the repo>

What it does, in order (all settings are random per run and live in THIS process's environment only):
  1. checks the ports are free; unsets every PG* variable (libpq) as backend/scripts/run-db-tests.sh does
  2. starts postgis/postgis:16-3.5 on 127.0.0.1:<db-port> only (55600-55604) as socalled-qa-<random>
  3. bootstraps the roles, migrates to head as salon_migrator/salon_owner, creates the platform Super Admin
     (QA_ADMIN_EMAIL, QA_ADMIN_PASSWORD, QA_ADMIN_TOTP_URI stay in the environment)
  4. starts uvicorn (APP_ENV=production, all six secrets), the email worker (file sender, writes
     backend/.mail), the cleanup worker, next dev for web and admin
  5. serves jobs: it runs every `<state-dir>/jobs/<id>.job` (one command line) with the secrets in its
     environment and writes `<id>.out` then `<id>.done` (the exit code). `<state-dir>/jobs/STOP` stops it.
  6. on STOP, Ctrl+C or any error it kills only the pids it started and removes the container.

    python scripts/qa-real-stack/stack.py --state-dir <folder> --cleanup    # after a hard kill

Files in <state-dir>: state.json (names, pids, ports; no secrets), *.log (process output), jobs/.
"""

import argparse
import base64
import json
import os
import re
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
IMAGE = "postgis/postgis:16-3.5"
DATABASE = "socalled_qa"
ALLOWED_DB_PORTS = (55600, 55601, 55602, 55603, 55604)
LOGIN_ROLES = {
    "salon_api": "DATABASE_URL",
    "salon_admin_api": "ADMIN_DATABASE_URL",
    "salon_migrator": "MIGRATION_DATABASE_URL",
    "salon_worker": "WORKER_DATABASE_URL",
    "salon_operator": "OPERATOR_DATABASE_URL",
}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
NEW_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)


def say(message: str) -> None:
    print(f"[qa-stack] {message}", flush=True)


def port_free(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return False
    except OSError:
        return True


def docker(*args: str, check: bool = True) -> str:
    env = {**os.environ, "MSYS_NO_PATHCONV": "1", "MSYS2_ARG_CONV_EXCL": "*"}
    result = subprocess.run(["docker", *args], capture_output=True, text=True, env=env)
    if check and result.returncode != 0:
        raise RuntimeError(f"docker {args[0]} failed: {result.stderr.strip()[:300]}")
    return result.stdout.strip()


def kill_tree(pid: int) -> None:
    """Only ever called with a pid this script started."""
    subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)


def read_endpoints(app: str) -> dict[str, str]:
    lines = (FRONTEND / "apps" / app / ".env.example").read_text(encoding="utf-8").splitlines()
    return {
        line.split("=", 1)[0]: line.split("=", 1)[1]
        for line in lines
        if "=" in line and not line.startswith("#")
    }


def wait_http(url: str, seconds: int, label: str) -> None:
    deadline = time.monotonic() + seconds
    last = ""
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=5) as response:  # noqa: S310 (local URL)
                if response.status < 500:
                    return
        except urllib.error.HTTPError as error:
            if error.code < 500:
                return
            last = f"HTTP {error.code}"
        except Exception as error:  # noqa: BLE001
            last = type(error).__name__
        time.sleep(1)
    raise RuntimeError(f"{label} did not answer at {url} in {seconds}s ({last})")


class Stack:
    def __init__(self, options: argparse.Namespace) -> None:
        self.options = options
        self.state_dir = Path(options.state_dir).resolve()
        self.container = ""
        self.pids: dict[str, int] = {}
        self.procs: list[subprocess.Popen] = []

    # ---------------------------------------------------------------- state
    def write_state(self, **extra: object) -> None:
        o = self.options
        state = {
            "container": self.container,
            "pids": self.pids,
            "db_port": o.db_port,
            "api_port": o.api_port,
            "web_port": o.web_port,
            "admin_port": o.admin_port,
            "database": DATABASE,
            **extra,
        }
        (self.state_dir / "state.json").write_text(json.dumps(state, indent=2), encoding="utf-8")

    # ---------------------------------------------------------------- environment
    def prepare_environment(self) -> None:
        o = self.options
        for name in [n for n in os.environ if re.fullmatch(r"PG[A-Z0-9_]*", n)]:
            del os.environ[name]
        if o.db_port not in ALLOWED_DB_PORTS:
            raise SystemExit("db-port must be 55600-55604")
        for port in (o.db_port, o.api_port, o.web_port, o.admin_port):
            if not port_free(port):
                raise SystemExit(f"port {port} is in use; choose another")
        env = os.environ
        env["APP_ENV"] = "production"
        env["POSTGRES_HOST"] = "127.0.0.1"
        env["POSTGRES_PORT"] = str(o.db_port)
        env["POSTGRES_USER"] = "postgres"
        env["POSTGRES_PASSWORD"] = secrets.token_hex(32)
        for role, variable in LOGIN_ROLES.items():
            env[variable] = (
                f"postgresql+psycopg://{role}:{secrets.token_hex(32)}@127.0.0.1:{o.db_port}/{DATABASE}"
            )
        env["MFA_ENCRYPTION_KEY"] = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("=")
        env["BFF_KEY_WEB"] = secrets.token_urlsafe(32)
        env["BFF_KEY_ADMIN"] = secrets.token_urlsafe(32)
        env["RATE_LIMIT_HMAC_KEY"] = secrets.token_urlsafe(32)
        env["ADMIN_ENTRY_TOKEN"] = secrets.token_hex(32)
        env["QA_WEB_URL"] = f"http://127.0.0.1:{o.web_port}"
        env["QA_ADMIN_URL"] = f"http://127.0.0.1:{o.admin_port}"
        env["QA_API_URL"] = f"http://127.0.0.1:{o.api_port}"
        env["QA_MAIL_DIR"] = str(BACKEND / ".mail")
        env["QA_ADMIN_EMAIL"] = "qa.superadmin@example.test"
        env["QA_ADMIN_PASSWORD"] = "Qa-" + secrets.token_urlsafe(18)
        env["QA_PASSWORD"] = "Qa-" + secrets.token_urlsafe(18)  # the password every other test account uses
        sys.path.insert(0, str(BACKEND))
        from app.db.envfile import load_env  # noqa: PLC0415
        from app.db.roles import LOGIN_ROLES as APP_ROLES  # noqa: PLC0415

        assert dict(APP_ROLES) == LOGIN_ROLES, "role list differs from app.db.roles"
        sys.path.insert(0, str(ROOT / "backend" / "scripts"))
        from db_tests_support import check_environment  # noqa: PLC0415

        problems = check_environment(load_env(), os.environ, APP_ROLES, o.db_port)
        if problems:
            raise SystemExit("REFUSED: " + "; ".join(problems))
        say(f"environment check passed: every database setting is 127.0.0.1:{o.db_port}")

    # ---------------------------------------------------------------- database
    def start_database(self) -> None:
        o = self.options
        self.container = f"socalled-qa-{secrets.token_hex(4)}"
        self.write_state()  # so --cleanup can find the container even after a failure
        created = docker(
            "create", "--name", self.container, "--label", "com.socalled.purpose=qa-real-stack",
            "--publish", f"127.0.0.1:{o.db_port}:5432", "--env", "POSTGRES_PASSWORD",
            "--tmpfs", "/var/lib/postgresql/data", "--shm-size", "256m", IMAGE,
            "-c", "fsync=off", "-c", "synchronous_commit=off", "-c", "full_page_writes=off",
            "-c", "max_connections=200",
        )
        docker("start", created)
        published = docker("port", created, "5432/tcp")
        if published.splitlines()[0] != f"127.0.0.1:{o.db_port}":
            raise RuntimeError(f"container publishes {published!r}, not 127.0.0.1:{o.db_port}")
        say(f"container {self.container} started on 127.0.0.1:{o.db_port}")
        deadline = time.monotonic() + 120
        while subprocess.run(
            ["docker", "exec", created, "pg_isready", "-q", "-h", "127.0.0.1", "-U", "postgres"],
            capture_output=True,
        ).returncode != 0:
            if time.monotonic() > deadline:
                raise RuntimeError("database not ready in 120s")
            time.sleep(1)
        import psycopg  # noqa: PLC0415

        for _ in range(60):
            try:
                with psycopg.connect(
                    host="127.0.0.1", port=o.db_port, user="postgres",
                    password=os.environ["POSTGRES_PASSWORD"], dbname="postgres", connect_timeout=3,
                ):
                    break
            except psycopg.Error:
                time.sleep(1)
        else:
            raise RuntimeError("administrator login never worked")

    def migrate_and_seed_admin(self) -> None:
        from alembic import command  # noqa: PLC0415
        from alembic.config import Config  # noqa: PLC0415

        from app.cli import create_super_admin  # noqa: PLC0415
        from app.core.secretbox import SecretBox  # noqa: PLC0415
        from app.db.bootstrap import bootstrap  # noqa: PLC0415
        from app.db.envfile import load_env  # noqa: PLC0415
        from app.db.session import Database  # noqa: PLC0415

        env = load_env()
        bootstrap(env, DATABASE)
        config = Config(str(BACKEND / "migrations" / "alembic.ini"))
        config.attributes["url"] = env["MIGRATION_DATABASE_URL"]
        command.upgrade(config, "head")
        say("roles bootstrapped, migrated to head")
        database = Database(env["OPERATOR_DATABASE_URL"])
        try:
            uri = create_super_admin(
                database, SecretBox(env["MFA_ENCRYPTION_KEY"]),
                email=env["QA_ADMIN_EMAIL"], name="QA Super Admin", password=env["QA_ADMIN_PASSWORD"],
            )
        finally:
            database.dispose()
        os.environ["QA_ADMIN_TOTP_URI"] = uri  # environment only; never printed
        say("platform Super Admin created (authenticator secret held in the environment)")

    # ---------------------------------------------------------------- processes
    def spawn(
        self, name: str, args: list[str], cwd: Path, env_extra: dict[str, str] | None = None,
        scrub: bool = False,
    ) -> None:
        log = open(self.state_dir / f"{name}.log", "wb")  # noqa: SIM115 (kept open for the child)
        env = {**os.environ, **(env_extra or {})}
        if scrub:  # the Next.js apps never get a database login, the MFA key or the other app's key
            hidden = re.compile(r"DATABASE_URL|^POSTGRES_|MFA_ENCRYPTION|BFF_KEY_|RATE_LIMIT|^QA_|^APP_ENV$")
            env = {k: v for k, v in env.items() if k in (env_extra or {}) or not hidden.search(k)}
        process = subprocess.Popen(
            args, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            creationflags=NEW_GROUP | NO_WINDOW,
        )
        self.procs.append(process)
        self.pids[name] = process.pid
        self.write_state()
        say(f"{name} started (pid {process.pid})")

    def worker_environment(self) -> dict[str, str]:
        return {
            "APP_ENV": "development",
            "EMAIL_SENDER": "file",
            "EMAIL_FROM": "SO-CALLED SALON <no-reply@example.test>",
            "WEB_BASE_URL": os.environ["QA_WEB_URL"],
            "LOG_LEVEL": "INFO",
        }

    def start_backend_processes(self) -> None:
        o = self.options
        mail = BACKEND / ".mail"
        if mail.exists():
            shutil.rmtree(mail)
        python = sys.executable
        self.spawn(
            "api",
            [python, "-m", "uvicorn", "app.main:create_app", "--factory", "--host", "127.0.0.1",
             "--port", str(o.api_port), "--no-access-log"],
            BACKEND,
        )
        wait_http(f"http://127.0.0.1:{o.api_port}/health/ready", 90, "API")
        self.spawn("email-worker", [python, "-m", "app.jobs.email_worker"], BACKEND, self.worker_environment())
        self.spawn("cleanup-worker", [python, "-m", "app.jobs.cleanup_worker"], BACKEND, {"APP_ENV": "development"})

    def next_args(self, app: str, port: int) -> list[str]:
        bin_path = FRONTEND / "apps" / app / "node_modules" / "next" / "dist" / "bin" / "next"
        return ["node", str(bin_path), "dev", "-p", str(port), "-H", "127.0.0.1"]

    def start_frontends(self) -> None:
        o = self.options
        common = {
            "API_BASE_URL": os.environ["QA_API_URL"],
            "NEXT_TELEMETRY_DISABLED": "1",
            "CLIENT_IP_HEADER": "x-forwarded-for",
            "BOOKING_ENABLED": "true",
            "MARKETPLACE_DEMO": "false",
        }
        web = {**read_endpoints("web"), **common, "BFF_KEY": os.environ["BFF_KEY_WEB"]}
        admin = {
            **read_endpoints("admin"),
            **common,
            "BFF_KEY": os.environ["BFF_KEY_ADMIN"],
            "ADMIN_ENTRY_TOKEN": os.environ["ADMIN_ENTRY_TOKEN"],
        }
        if o.only in ("all", "web"):
            self.spawn("web", self.next_args("web", o.web_port), FRONTEND / "apps" / "web", web, scrub=True)
        if o.only in ("all", "admin"):
            self.spawn("admin", self.next_args("admin", o.admin_port), FRONTEND / "apps" / "admin", admin, scrub=True)
        if o.only in ("all", "web"):
            wait_http(f"{os.environ['QA_WEB_URL']}/robots.txt", 180, "web app")
        if o.only in ("all", "admin"):
            wait_http(f"{os.environ['QA_ADMIN_URL']}/robots.txt", 180, "admin app")

    # ---------------------------------------------------------------- jobs
    def serve_jobs(self) -> None:
        jobs = self.state_dir / "jobs"
        jobs.mkdir(exist_ok=True)
        for old in jobs.iterdir():
            old.unlink()
        (self.state_dir / "READY").write_text("ready", encoding="utf-8")
        say("ready; waiting for jobs")
        while True:
            if (jobs / "STOP").exists():
                say("STOP received")
                return
            for job in sorted(jobs.glob("*.job")):
                text = job.read_text(encoding="utf-8").strip()
                job.unlink()
                name = job.stem
                say(f"job {name}")
                with open(jobs / f"{name}.out", "wb") as out:
                    try:
                        code = subprocess.run(
                            text, shell=True, cwd=ROOT, env=os.environ, stdout=out,
                            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                            timeout=self.options.job_timeout,
                        ).returncode
                    except subprocess.TimeoutExpired:
                        code = 124
                (jobs / f"{name}.done").write_text(str(code), encoding="utf-8")
            time.sleep(1)

    # ---------------------------------------------------------------- teardown
    def teardown(self) -> None:
        for name, pid in list(self.pids.items()):
            kill_tree(pid)
            say(f"stopped {name} (pid {pid})")
        for process in self.procs:
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
        if self.container:
            say(f"removing container {self.container}")
            docker("rm", "-f", "-v", self.container, check=False)
            leftovers = docker("ps", "-a", "--filter", f"name={self.container}", "--format", "{{.Names}}")
            say("container removed" if not leftovers else "CONTAINER STILL PRESENT")
        shutil.rmtree(BACKEND / ".mail", ignore_errors=True)
        (self.state_dir / "READY").unlink(missing_ok=True)
        (self.state_dir / "DOWN").write_text("down", encoding="utf-8")

    def run(self) -> int:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        (self.state_dir / "DOWN").unlink(missing_ok=True)
        try:
            self.prepare_environment()
            self.start_database()
            self.migrate_and_seed_admin()
            self.start_backend_processes()
            self.start_frontends()
            self.serve_jobs()
            return 0
        except BaseException as error:  # noqa: BLE001
            say(f"FAILED: {type(error).__name__}: {str(error)[:300]}")
            return 1
        finally:
            self.teardown()


def cleanup(state_dir: Path) -> int:
    state = json.loads((state_dir / "state.json").read_text(encoding="utf-8"))
    for name, pid in state.get("pids", {}).items():
        kill_tree(int(pid))
        say(f"stopped {name} (pid {pid})")
    if state.get("container"):
        docker("rm", "-f", "-v", state["container"], check=False)
        say(f"removed container {state['container']}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--state-dir", required=True)
    parser.add_argument("--db-port", type=int, default=55601)
    parser.add_argument("--api-port", type=int, default=8000)
    parser.add_argument("--web-port", type=int, default=3000)
    parser.add_argument("--admin-port", type=int, default=3001)
    parser.add_argument("--only", choices=("all", "web", "admin"), default="all")
    parser.add_argument("--job-timeout", type=int, default=1500)
    parser.add_argument("--cleanup", action="store_true")
    options = parser.parse_args()
    if options.cleanup:
        return cleanup(Path(options.state_dir))
    return Stack(options).run()


if __name__ == "__main__":
    sys.exit(main())
