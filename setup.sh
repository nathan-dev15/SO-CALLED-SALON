#!/usr/bin/env bash
# SO-CALLED SALON — fresh Linux machine setup
# Tested on Ubuntu 22.04 / 24.04. Run once after cloning the repo.
# Usage: bash setup.sh

set -euo pipefail

echo "=== SO-CALLED SALON setup ==="

# ── 1. System packages ────────────────────────────────────────────────────────
echo "[1/6] Installing system packages..."
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends \
  build-essential curl git ca-certificates \
  postgresql-client libpq-dev \
  python3.12 python3.12-venv python3.12-dev \
  2>/dev/null

# ── 2. Node 20 + corepack + pnpm ─────────────────────────────────────────────
echo "[2/6] Installing Node 20..."
if ! command -v node &>/dev/null || [[ "$(node --version)" != v20* ]]; then
  curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash - 2>/dev/null
  sudo apt-get install -y nodejs 2>/dev/null
fi
sudo npm install -g corepack@latest 2>/dev/null
corepack enable
corepack prepare pnpm@10.11.0 --activate
echo "  Node $(node --version), pnpm $(pnpm --version)"

# ── 3. Python virtual environment ────────────────────────────────────────────
echo "[3/6] Creating Python virtual environment..."
BACKEND_DIR="$(pwd)/backend"
if [ ! -d "$BACKEND_DIR/.venv" ]; then
  python3.12 -m venv "$BACKEND_DIR/.venv"
fi
source "$BACKEND_DIR/.venv/bin/activate"
pip install --upgrade pip --quiet
pip install -r "$BACKEND_DIR/requirements-dev.txt" --quiet
echo "  Python $(python --version), packages installed"

# ── 4. Frontend dependencies ──────────────────────────────────────────────────
echo "[4/6] Installing frontend dependencies..."
cd frontend
corepack pnpm install --frozen-lockfile
cd ..
echo "  Frontend packages installed"

# ── 5. Environment file ───────────────────────────────────────────────────────
echo "[5/6] Checking environment files..."
if [ ! -f "$BACKEND_DIR/.env" ]; then
  cp "$BACKEND_DIR/.env.example" "$BACKEND_DIR/.env"
  echo "  Created backend/.env from .env.example — fill in real values before running"
else
  echo "  backend/.env already exists — skipping"
fi

if [ ! -f "frontend/apps/web/.env.local" ]; then
  cp frontend/apps/web/.env.example frontend/apps/web/.env.local
  echo "  Created frontend/apps/web/.env.local from .env.example"
fi

if [ ! -f "frontend/apps/admin/.env.local" ]; then
  cp frontend/apps/admin/.env.example frontend/apps/admin/.env.local
  echo "  Created frontend/apps/admin/.env.local from .env.example"
fi

# ── 6. Done ───────────────────────────────────────────────────────────────────
echo "[6/6] Setup complete."
echo ""
echo "Next steps:"
echo "  1. Fill in backend/.env with your PostgreSQL URL and secret keys"
echo "  2. Run database bootstrap:  source backend/.venv/bin/activate && cd backend && python -m app.db.bootstrap"
echo "  3. Run migrations:          alembic upgrade head"
echo "  4. Start backend:           uvicorn app.main:app --reload"
echo "  5. Start frontend:          cd frontend && corepack pnpm dev"
echo ""
echo "Run tests:"
echo "  Backend:   cd backend && source .venv/bin/activate && pytest"
echo "  Frontend:  cd frontend && corepack pnpm test"
echo "  E2e:       cd frontend && corepack pnpm exec playwright test"
