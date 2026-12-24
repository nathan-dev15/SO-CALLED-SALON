#!/usr/bin/env bash
# Runs backend/tests/db and backend/tests/integration against a PostgreSQL 16 + PostGIS server
# that exists only for this run: a Docker container bound to 127.0.0.1:55432, removed at the end.
#
#   bash backend/scripts/run-db-tests.sh                          # all of tests/db and tests/integration
#   bash backend/scripts/run-db-tests.sh -x -k isolation          # extra arguments go to pytest
#   bash backend/scripts/run-db-tests.sh tests/db/test_migrations.py   # only the paths you name
#
# Works in Git Bash on Windows and in bash on Linux. Needs Docker with Linux containers, Python
# 3.12 or newer and the backend requirements (python -m pip install -r requirements-dev.txt).
#
# What it does, in this order:
#   1. checks that the Docker engine answers, that the port is free and that Python can import
#      what the tests import. Nothing is started if one of these fails.
#   2. makes up random passwords for this run (none is printed, none is written to a file) and
#      exports EVERY setting the tests read: POSTGRES_HOST, POSTGRES_PORT, POSTGRES_USER,
#      POSTGRES_PASSWORD and the five role URLs, all pointing at 127.0.0.1 and the container
#      port. Variables of libpq (PGHOST, PGHOSTADDR, ...) are removed from the environment.
#   3. refuses to go on (exit 13) unless the tests, resolving their settings with the same
#      load_env() as always, would reach only 127.0.0.1 or localhost on that port. This holds
#      even in the main tree, where backend/.env would otherwise fill any setting left unset.
#   4. creates and starts the container, waits until the administrator login works.
#   5. runs: python -m pytest tests/db tests/integration -q [your arguments]
#   6. prints counts per directory, then ALWAYS removes the container it started (also on
#      Ctrl+C or an error). A hard kill of this script cannot run that step: then remove the
#      container named in the first lines of output with: docker rm -f <name>
#
# Environment (all optional):
#   SALON_TEST_DB_IMAGE  image to start             default postgis/postgis:16-3.5
#   SALON_TEST_DB_PORT   host port, 55432-55436 or 55600-55604 (default 55432; Windows may reserve 55425-55524)
#   PYTHON               interpreter to use         default python, then python3
#
# Exit codes: 0 all passed; 1 to 5 as pytest (1 = some tests failed); 10 Docker not usable;
# 11 port in use; 12 database not ready; 13 refused for safety; 14 Python setup problem.

if [ -z "${BASH_VERSION:-}" ]; then
  echo "run-db-tests.sh needs bash: bash backend/scripts/run-db-tests.sh" >&2
  exit 14
fi

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$(dirname "$SCRIPT_DIR")"

IMAGE="${SALON_TEST_DB_IMAGE:-postgis/postgis:16-3.5}"
PORT="${SALON_TEST_DB_PORT:-55432}"
BIND_ADDRESS="127.0.0.1"
READY_SECONDS=120

EX_DOCKER=10
EX_PORT=11
EX_NOT_READY=12
EX_REFUSED=13
EX_SETUP=14

# Login role and the variable that holds its URL. The same pairs as LOGIN_ROLES in
# app/db/roles.py; the safety check in step 3 fails if the two ever differ.
ROLE_VARIABLES=(
  "salon_api:DATABASE_URL"
  "salon_admin_api:ADMIN_DATABASE_URL"
  "salon_migrator:MIGRATION_DATABASE_URL"
  "salon_worker:WORKER_DATABASE_URL"
  "salon_operator:OPERATOR_DATABASE_URL"
)

CONTAINER_NAME="socalled-dbtest-$$-${RANDOM}"
CONTAINER_ID=""
SCRATCH=""

say() { printf '[run-db-tests] %s\n' "$*"; }
warn() { printf '[run-db-tests] WARNING: %s\n' "$*" >&2; }
fail() {
  local code="$1"
  shift
  printf '[run-db-tests] ERROR: %s\n' "$*" >&2
  exit "$code"
}

usage() {
  sed -n '2,/^$/p' "${BASH_SOURCE[0]}" | sed -e 's/^# \{0,1\}//'
}

# Git Bash rewrites arguments that look like Unix paths (--tmpfs /var/lib/...) for Windows
# programs. Docker needs them untouched; the Python calls below use relative paths instead.
docker_cli() { MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' docker "$@"; }

cleanup() {
  local status=$?
  trap - EXIT
  if [ -n "$CONTAINER_ID" ]; then
    say "Removing the throw-away database container ${CONTAINER_NAME}..."
    if docker_cli rm -f -v "$CONTAINER_ID" >/dev/null 2>&1; then
      say "Container removed."
    else
      warn "could not remove the container. Remove it yourself: docker rm -f ${CONTAINER_NAME}"
    fi
  fi
  if [ -n "$SCRATCH" ]; then
    rm -rf -- "$SCRATCH"
  fi
  exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP

case "${1:-}" in
  --help | -h)
    usage
    exit 0
    ;;
esac

cd "$BACKEND_DIR"
HELPER="scripts/db_tests_support.py"

case "$PORT" in
  55432 | 55433 | 55434 | 55435 | 55436 | 55600 | 55601 | 55602 | 55603 | 55604) ;;
  *) fail "$EX_SETUP" "SALON_TEST_DB_PORT must be 55432 to 55436 or 55600 to 55604, the ranges kept for test databases." ;;
esac

# --- 1. Checks. Nothing has been started yet. ---------------------------------------------

command -v docker >/dev/null 2>&1 \
  || fail "$EX_DOCKER" "docker was not found. Install Docker Desktop (Windows) or Docker Engine (Linux)."

if timeout --version >/dev/null 2>&1; then
  docker_info=(timeout 60 docker)
else
  docker_info=(docker)
fi
if ! MSYS_NO_PATHCONV=1 "${docker_info[@]}" info >/dev/null 2>&1; then
  fail "$EX_DOCKER" "The Docker engine is not running or not reachable by this user. On Windows, start Docker Desktop and wait until it says the engine is running, then run this command again. Nothing was started."
fi
if [ "$(docker_cli info --format '{{.OSType}}' 2>/dev/null | tr -d '\r')" != "linux" ]; then
  fail "$EX_DOCKER" "Docker is set to Windows containers. Switch Docker Desktop to Linux containers."
fi

find_python() {
  local candidate
  for candidate in "${PYTHON:-}" python python3; do
    if [ -n "$candidate" ] \
      && "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' >/dev/null 2>&1; then
      printf '%s' "$candidate"
      return 0
    fi
  done
  return 1
}
PYTHON_BIN="$(find_python)" \
  || fail "$EX_SETUP" "Python 3.12 or newer was not found. Put it on PATH or set PYTHON."
"$PYTHON_BIN" "$HELPER" deps || exit "$?"

if ! "$PYTHON_BIN" "$HELPER" port-free "$PORT"; then
  listing="$(docker_cli ps --filter "publish=${PORT}" --format '{{.Names}} ({{.Image}})' 2>/dev/null | tr -d '\r' || true)"
  warn "Port ${PORT} is in use. Another test run, or a container left behind by an earlier run, may hold it."
  if [ -n "$listing" ]; then
    warn "Docker containers publishing it: ${listing}"
    warn "If one is a leftover of this script (name starts with socalled-dbtest-), remove it: docker rm -f <name>"
  fi
  exit "$EX_PORT"
fi

# --- 2. Settings: every variable the tests read, none left to backend/.env. ---------------

random_secret() {
  "$PYTHON_BIN" -c 'import secrets, sys; sys.stdout.write(secrets.token_hex(32))' | tr -d '\r\n'
}

# libpq reads PGHOST, PGHOSTADDR, PGSERVICE and more. PGHOSTADDR would redirect a connection
# even though the host is given, so none of them may reach the tests.
while IFS= read -r name; do
  unset "$name"
done < <(compgen -e | grep -E '^PG[A-Z0-9_]*$' || true)

secret="$(random_secret)"
[ -n "$secret" ] || fail "$EX_SETUP" "Could not make a random password."
export POSTGRES_PASSWORD="$secret"
export POSTGRES_HOST="$BIND_ADDRESS"
export POSTGRES_PORT="$PORT"
export POSTGRES_USER="postgres"
export POSTGRES_DB="postgres"
export APP_ENV="test"
for entry in "${ROLE_VARIABLES[@]}"; do
  role="${entry%%:*}"
  variable="${entry#*:}"
  secret="$(random_secret)"
  [ -n "$secret" ] || fail "$EX_SETUP" "Could not make a random password."
  export "${variable}=postgresql+psycopg://${role}:${secret}@${BIND_ADDRESS}:${PORT}/socalled_test"
done
secret=""

# --- 3. Safety check, before anything is started. -----------------------------------------

"$PYTHON_BIN" "$HELPER" check-env "$PORT" || exit "$?"

# --- 4. The throw-away database. ----------------------------------------------------------

if ! docker_cli image inspect "$IMAGE" >/dev/null 2>&1; then
  say "Pulling ${IMAGE}. This happens once and can take several minutes; later runs reuse the image."
  docker_cli pull -q "$IMAGE" >/dev/null \
    || fail "$EX_DOCKER" "Could not pull ${IMAGE}. Check the network and that Docker is signed in if the registry asks."
fi

say "Starting ${CONTAINER_NAME} from ${IMAGE} on ${BIND_ADDRESS}:${PORT}"
# POSTGRES_PASSWORD is given by name only, so its value never appears on a command line. The
# data directory is memory only and the server skips fsync: this database is thrown away.
created="$(docker_cli create \
  --name "$CONTAINER_NAME" \
  --label com.socalled.purpose=db-tests \
  --publish "${BIND_ADDRESS}:${PORT}:5432" \
  --env POSTGRES_PASSWORD \
  --tmpfs /var/lib/postgresql/data \
  --shm-size 256m \
  "$IMAGE" \
  -c fsync=off -c synchronous_commit=off -c full_page_writes=off -c max_connections=200)" \
  || fail "$EX_NOT_READY" "Docker could not create the container."
CONTAINER_ID="$(printf '%s' "$created" | tr -d '\r\n')"
docker_cli start "$CONTAINER_ID" >/dev/null \
  || fail "$EX_NOT_READY" "Docker could not start the container (is port ${PORT} reserved by Windows or another program?)."

published="$(docker_cli port "$CONTAINER_ID" 5432/tcp 2>/dev/null | tr -d '\r' || true)"
if [ "$published" != "${BIND_ADDRESS}:${PORT}" ]; then
  fail "$EX_REFUSED" "The container does not publish exactly ${BIND_ADDRESS}:${PORT} (Docker reports: ${published:-nothing})."
fi

say "Waiting for the database (up to ${READY_SECONDS} seconds)..."
deadline=$((SECONDS + READY_SECONDS))
# Over TCP: while the image sets itself up, its temporary server listens on the socket only.
until docker_cli exec "$CONTAINER_ID" pg_isready -q -h 127.0.0.1 -U postgres >/dev/null 2>&1; do
  running="$(docker_cli inspect -f '{{.State.Running}}' "$CONTAINER_ID" 2>/dev/null | tr -d '\r' || true)"
  if [ "$running" != "true" ]; then
    docker_cli logs --tail 25 "$CONTAINER_ID" >&2 || true
    fail "$EX_NOT_READY" "The database container stopped before it was ready."
  fi
  if [ "$SECONDS" -ge "$deadline" ]; then
    docker_cli logs --tail 25 "$CONTAINER_ID" >&2 || true
    fail "$EX_NOT_READY" "The database was not ready after ${READY_SECONDS} seconds."
  fi
  sleep 1
done
"$PYTHON_BIN" "$HELPER" probe "$PORT" || exit "$?"

# --- 5. The tests. -------------------------------------------------------------------------

targets=(tests/db tests/integration)
for argument in "$@"; do
  case "$argument" in
    -*) ;;
    *)
      if [ -e "${argument%%::*}" ]; then
        targets=()
        break
      fi
      ;;
  esac
done

SCRATCH="$(mktemp -d)"
junit_report="${SCRATCH}/junit.xml"
if command -v cygpath >/dev/null 2>&1; then
  junit_report="$(cygpath -m "$junit_report")"
fi

# Last gate: pytest does not start unless the settings still point at the container only.
"$PYTHON_BIN" "$HELPER" check-env "$PORT" >/dev/null || exit "$?"

say "Running pytest. Output follows."
started=$SECONDS
set +e
"$PYTHON_BIN" -m pytest ${targets[@]+"${targets[@]}"} -q --junitxml="$junit_report" "$@"
pytest_status=$?
set -e

"$PYTHON_BIN" "$HELPER" summary "$junit_report" || true
say "pytest exit code: ${pytest_status} after $((SECONDS - started)) seconds"
exit "$pytest_status"
