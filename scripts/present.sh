#!/usr/bin/env bash
# One-click local run for presenting: infra (Colima + Postgres + RabbitMQ), Ollama, the API with agents, the
# dashboard, a ready-made demo account, then opens the browser. Close the window or press Ctrl+C to stop everything
# this script started. Launched from the Desktop shortcut (~/Desktop/Start HMAP.command).
#
# Demo account (local test values only; override with HMAP_SEED_EMAIL / HMAP_SEED_PASSWORD). The demo password is
# shorter than the platform's password rules allow, so it is written straight into the database for this one account;
# register and change-password still enforce the rules. LLM mode, cloud keys etc. come from the repo's .env as usual.
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.nvm/versions/node/v20.20.1/bin:$PATH"

EMAIL="${HMAP_SEED_EMAIL:-demo@example.test}"
PASSWORD="${HMAP_SEED_PASSWORD:-11111111}"
API=http://127.0.0.1:8000
WEB=http://127.0.0.1:3000
LOGS="$ROOT/logs/present"
mkdir -p "$LOGS"
if docker compose version >/dev/null 2>&1; then COMPOSE="docker compose"; else COMPOSE=docker-compose; fi

pids=()
started_ollama=0
started_colima=0

say() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
fail() { printf '\n\033[1;31mFAILED: %s\033[0m\n' "$*"; read -r -p "Press Enter to close..." _; exit 1; }

cleanup() {
  trap - EXIT INT TERM HUP
  say "Stopping everything..."
  for pid in "${pids[@]:-}"; do [ -n "$pid" ] && pkill -TERM -P "$pid" 2>/dev/null; kill "$pid" 2>/dev/null; done
  for p in 8000 3000; do lsof -ti "tcp:$p" -sTCP:LISTEN 2>/dev/null | xargs kill 2>/dev/null; done
  sleep 3   # give the API time to shut down cleanly before the infra goes away, then force anything left
  for p in 8000 3000; do lsof -ti "tcp:$p" -sTCP:LISTEN 2>/dev/null | xargs kill -9 2>/dev/null; done
  pkill -9 -f "uvicorn hmap.api.app" 2>/dev/null
  if [ "$started_ollama" = 1 ]; then pkill -f "ollama serve" 2>/dev/null; fi
  $COMPOSE -f infra/docker-compose.yml stop >/dev/null 2>&1
  if [ "$started_colima" = 1 ]; then colima stop >/dev/null 2>&1; fi
  echo "Stopped."
}
trap cleanup EXIT INT TERM HUP

port_busy() { lsof -nP -iTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1; }
for p in 8000 3000; do
  port_busy "$p" && fail "port $p is already in use (another copy running?). Close it and try again."
done

wait_for() {  # url, name, seconds
  for _ in $(seq "$3"); do curl -fsS -o /dev/null "$1" 2>/dev/null && return 0; sleep 1; done
  return 1
}

say "1/5 Docker (Colima) + Postgres + RabbitMQ"
if ! colima status >/dev/null 2>&1; then
  colima start || fail "colima start"
  started_colima=1
fi
$COMPOSE -f infra/docker-compose.yml up -d --wait || fail "postgres/rabbitmq did not start"
scripts/infra_init.sh >/dev/null || fail "database init"

say "2/5 Ollama (local model fallback)"
if curl -fsS -o /dev/null http://127.0.0.1:11434/api/tags 2>/dev/null; then
  echo "already running"
else
  OLLAMA_MODELS=/Volumes/Tirth_SSD/ollama OLLAMA_MAX_LOADED_MODELS=2 ollama serve >"$LOGS/ollama.log" 2>&1 &
  started_ollama=1
  wait_for http://127.0.0.1:11434/api/tags ollama 30 || echo "warning: Ollama did not start (cloud keys still work)"
fi

say "3/5 API + agents (port 8000)"
(cd backend && HMAP_BUS=rabbitmq HMAP_STORE=postgres HMAP_RUN_AGENTS=true \
  exec uv run --frozen uvicorn hmap.api.app:create_app --factory --host 127.0.0.1 --port 8000) \
  >"$LOGS/api.log" 2>&1 &
pids+=($!)
wait_for "$API/api/health" api 120 || { tail -30 "$LOGS/api.log"; fail "API did not start (log: logs/present/api.log)"; }

say "4/5 Dashboard (port 3000)"
(cd frontend && { [ -d node_modules ] || npm ci; } && exec npm run dev) >"$LOGS/web.log" 2>&1 &
pids+=($!)
wait_for "$WEB/login" web 120 || { tail -30 "$LOGS/web.log"; fail "dashboard did not start (log: logs/present/web.log)"; }

say "5/5 Demo account"
# create the account through the API if it does not exist yet (with a throwaway password that passes the rules)
reg=$(printf '{"name":"Demo presenter","email":"%s","password":"%s"}' "$EMAIL" "demo-$(uuidgen)")
curl -fsS -o /dev/null -H 'Content-Type: application/json' -d "$reg" "$API/api/auth/register" 2>/dev/null \
  && echo "account created"
# then set the demo password directly (bypasses the password rules for this account only)
hash=$(cd backend && HMAP_DEMO_PW="$PASSWORD" uv run --frozen python -c \
  'import os; from hmap.services.accounts.security import hash_password; print(hash_password(os.environ["HMAP_DEMO_PW"]))')
email_sql=$(printf '%s' "$EMAIL" | tr '[:upper:]' '[:lower:]' | sed "s/'/''/g")
updated=$(docker exec -i hmap-postgres-1 psql -U hmap -d hmap -qtA \
  -c "UPDATE users SET password_hash = '$hash', updated_at = now() WHERE email = '$email_sql' RETURNING email;")
[ -n "$updated" ] && echo "account ready" || echo "warning: could not set the demo password (see logs/present/api.log)"

[ -n "${HMAP_NO_OPEN:-}" ] || open "$WEB/login"
printf '\n\033[1;32mHMAP is running at %s\033[0m\n' "$WEB"
printf '  Sign in with:  %s  /  %s\n' "$EMAIL" "$PASSWORD"
printf '  Logs: logs/present/   Keep this window open. Press Ctrl+C (or close it) to stop.\n\n'
wait
