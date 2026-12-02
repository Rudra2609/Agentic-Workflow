#!/usr/bin/env bash
# scripts/host.sh — host the backend on this laptop for the team (deployment, 2026-12-01). The dashboard runs on
# Vercel; it reaches this backend through a Tailscale Funnel (a public HTTPS address, outgoing connections only).
#   scripts/host.sh start        Postgres + RabbitMQ, migrations, API + agents (cloud keys only, no Ollama),
#                                the Funnel on port 8000, and keeps the Mac awake while the API runs
#   scripts/host.sh restart      load new code: restart the API + agents (infra, Tailscale, Funnel stay up)
#   scripts/host.sh stop         stop all of it (API, agents, Funnel, Tailscale, infra, Colima, keep-awake)
#   scripts/host.sh status       what is running and the public address
#   scripts/host.sh awake on|off keep the Mac awake (or not) without hosting
# Per-person settings go in .env.host (git-ignored, like .env): HMAP_PUBLIC_URL (the Vercel address),
# HMAP_SIGNUP_APPROVER (approves each new account by email) and/or HMAP_SIGNUP_EMAILS, HMAP_ADMIN_EMAILS; any limit below can be overridden there.
# Keys stay in .env. Logs: logs/host/. Tailscale state: ~/.local/share/hmap-tailscale (userspace mode, no sudo).
set -uo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
state="$root/data/host"; logs="$root/logs/host"; mkdir -p "$state" "$logs"
TS_DIR="$HOME/.local/share/hmap-tailscale"; mkdir -p "$TS_DIR"
API=http://127.0.0.1:8000
if docker compose version >/dev/null 2>&1; then COMPOSE="docker compose"; else COMPOSE=docker-compose; fi

say() { printf '\033[1;36m==> %s\033[0m\n' "$*"; }
fail() { printf '\033[1;31mhost: %s\033[0m\n' "$*"; exit 1; }
up() { curl -fsS -o /dev/null "$1" 2>/dev/null; }
alive() { [ -f "$state/$1.pid" ] && kill -0 "$(cat "$state/$1.pid")" 2>/dev/null; }
ts() { tailscale --socket="$TS_DIR/tailscaled.sock" "$@"; }
ts_url() { ts status --json 2>/dev/null | python3 -c "import json,sys
d=json.load(sys.stdin); n=(d.get('Self') or {}).get('DNSName','').rstrip('.')
print('https://'+n if d.get('BackendState')=='Running' and n else '')" 2>/dev/null; }

stop_pid() {  # name: TERM the process and its children, then forget it
  local f="$state/$1.pid"
  [ -f "$f" ] || return 0
  local pid; pid=$(cat "$f")
  pkill -TERM -P "$pid" 2>/dev/null; kill -TERM "$pid" 2>/dev/null
  rm -f "$f"
}

awake_on() {  # caffeinate: no idle or system sleep (system sleep only while on power: plug the charger in)
  alive awake && return 0
  if [ -n "${1:-}" ]; then nohup caffeinate -ims -w "$1" >/dev/null 2>&1 & else nohup caffeinate -ims >/dev/null 2>&1 & fi
  echo $! >"$state/awake.pid"
}

start_tailscale() {
  if ! ts status >/dev/null 2>&1 && ! pgrep -f "tailscaled.*$TS_DIR" >/dev/null; then
    nohup tailscaled --tun=userspace-networking --state="$TS_DIR/tailscaled.state" --statedir="$TS_DIR" \
      --socket="$TS_DIR/tailscaled.sock" --port=0 >"$logs/tailscaled.log" 2>&1 &
    echo $! >"$state/tailscaled.pid"
    for _ in $(seq 20); do ts status >/dev/null 2>&1 && break; ts status 2>&1 | grep -q "Logged out" && break; sleep 0.5; done
  fi
  if [ -z "$(ts_url)" ]; then
    (ts login >"$logs/tailscale-login.log" 2>&1 &)
    for _ in $(seq 20); do grep -q "https://login.tailscale.com" "$logs/tailscale-login.log" 2>/dev/null && break; sleep 0.5; done
    url=$(grep -oE 'https://login.tailscale.com/[A-Za-z0-9/]+' "$logs/tailscale-login.log" | head -1)
    echo "  sign in to Tailscale once: ${url:-see logs/host/tailscale-login.log}"
    for _ in $(seq 300); do [ -n "$(ts_url)" ] && break; sleep 1; done
    [ -n "$(ts_url)" ] || fail "Tailscale is not signed in (open the link above, then run this again)"
  fi
}

load_env() {
  [ -f .env.host ] && { set -a; . ./.env.host; set +a; }
  # hosting defaults (anything set in .env.host or the shell wins)
  export HMAP_BUS=rabbitmq HMAP_STORE=postgres HMAP_RUN_AGENTS=false
  : "${HMAP_LLM_MODE:=live}" "${HMAP_LOCAL_MODELS:=false}" "${HMAP_WARMUP:=false}" "${HMAP_RESEARCH_MODE:=online}"
  : "${HMAP_COOKIE_SECURE:=true}" "${HMAP_ALLOW_REGISTRATION:=true}" "${HMAP_RETRY_DELAYS_S:=5,30,120}"
  : "${HMAP_MAX_ACTIVE_PROJECTS:=3}" "${HMAP_MAX_ACTIVE_PROJECTS_PER_USER:=1}" "${HMAP_MAX_RUNS_PER_DAY:=10}"
  : "${HMAP_MAX_PROJECTS_PER_USER:=15}"
  export HMAP_LLM_MODE HMAP_LOCAL_MODELS HMAP_WARMUP HMAP_RESEARCH_MODE HMAP_COOKIE_SECURE HMAP_ALLOW_REGISTRATION \
    HMAP_RETRY_DELAYS_S HMAP_MAX_ACTIVE_PROJECTS HMAP_MAX_ACTIVE_PROJECTS_PER_USER HMAP_MAX_RUNS_PER_DAY \
    HMAP_MAX_PROJECTS_PER_USER
  # safety: never open sign-up to the internet, and the dashboard must be the HTTPS Vercel address
  case "${HMAP_PUBLIC_URL:-}" in https://*) ;; *) fail "set HMAP_PUBLIC_URL=https://<your-app>.vercel.app in .env.host";; esac
  if [ "$HMAP_ALLOW_REGISTRATION" = true ] && [ -z "${HMAP_SIGNUP_EMAILS:-}" ] && [ -z "${HMAP_SIGNUP_APPROVER:-}" ]; then
    fail "set HMAP_SIGNUP_APPROVER (you approve each new account by email) or HMAP_SIGNUP_EMAILS in .env.host"
  fi
  if [ -n "${HMAP_SIGNUP_APPROVER:-}" ] && [ -z "${HMAP_SMTP_HOST:-$(sed -n 's/^HMAP_SMTP_HOST=\([^ #]*\).*/\1/p' .env 2>/dev/null | tail -1)}" ]; then
    fail "HMAP_SIGNUP_APPROVER needs real email: set HMAP_SMTP_HOST, _USERNAME, _PASSWORD and _FROM in .env"
  fi
  [ -n "${HMAP_ADMIN_EMAILS:-}" ] || echo "  note: HMAP_ADMIN_EMAILS is empty, so nobody can change model settings"
}

start_app() {  # API + agents; keep-awake follows the API
  say "API + agents (cloud keys only, local models off)"
  (cd backend && exec uv run --frozen uvicorn hmap.api.app:create_app --factory --host 127.0.0.1 --port 8000 \
     --log-level warning) >>"$logs/api.log" 2>&1 &
  echo $! >"$state/api.pid"
  (cd backend && exec uv run --frozen hmap-agents run --all) >>"$logs/agents.log" 2>&1 &
  echo $! >"$state/agents.pid"
  for _ in $(seq 120); do up "$API/api/health" && break; sleep 1; done
  up "$API/api/health" || { tail -20 "$logs/api.log"; stop_app; fail "the API did not start (logs/host/api.log)"; }
  awake_on "$(cat "$state/api.pid")"
  echo "  keeping the Mac awake while the API runs (keep the charger in; closing the lid still sleeps it)"
}

stop_app() {
  stop_pid awake; stop_pid agents; stop_pid api
  for _ in $(seq 8); do pgrep -f "uvicorn hmap.api.app|hmap-agents run --all" >/dev/null || break; sleep 1; done
  pkill -9 -f "uvicorn hmap.api.app" 2>/dev/null; pkill -9 -f "hmap-agents run --all" 2>/dev/null
}

restart() {  # new code: API + agents only; infra, Tailscale and the Funnel stay up (the public address keeps working)
  alive api || fail "not hosting (scripts/host.sh start)"
  load_env
  stop_app
  start_app
  echo "restarted: $(ts_url)"
}

start() {
  alive api && { echo "already hosting: $(ts_url)  (scripts/host.sh stop first)"; exit 0; }
  load_env

  say "infra: Postgres + RabbitMQ"
  if ! docker info >/dev/null 2>&1; then colima start >"$logs/colima.log" 2>&1 || fail "colima start (logs/host/colima.log)"; fi
  $COMPOSE -f infra/docker-compose.yml up -d --wait >"$logs/infra.log" 2>&1 || fail "postgres/rabbitmq (logs/host/infra.log)"
  # "healthy" can come before RabbitMQ accepts AMQP connections on a cold start: wait for the port itself
  for _ in $(seq 60); do
    docker exec hmap-rabbitmq-1 rabbitmq-diagnostics -q check_port_connectivity >/dev/null 2>&1 && break; sleep 1
  done
  scripts/infra_init.sh >>"$logs/infra.log" 2>&1 || fail "database init (logs/host/infra.log)"
  (cd backend && uv run --frozen python -c "from hmap.db.migrate import upgrade; upgrade()") >"$logs/migrate.log" 2>&1 \
    || fail "migrations (logs/host/migrate.log)"

  start_app

  say "Tailscale Funnel (public HTTPS address)"
  start_tailscale
  ts funnel --bg 8000 >"$logs/funnel.log" 2>&1 || { cat "$logs/funnel.log"; fail "funnel (enable Funnel for this tailnet with the link above, then run start again)"; }
  url=$(ts_url)
  printf '\n\033[1;32mbackend hosted at %s\033[0m  (dashboard: %s)\n' "$url" "$HMAP_PUBLIC_URL"
  echo "  on Vercel: HMAP_API_ORIGIN=$url  NEXT_PUBLIC_WS_URL=$url   Stop: scripts/host.sh stop"
}

stop() {
  ts funnel reset >/dev/null 2>&1
  stop_app
  stop_pid tailscaled; pkill -f "tailscaled.*$TS_DIR" 2>/dev/null
  if docker info >/dev/null 2>&1; then $COMPOSE -f infra/docker-compose.yml stop >/dev/null 2>&1; colima stop >/dev/null 2>&1; fi
  echo "stopped"
}

status() {
  for name in api agents awake tailscaled; do
    if alive "$name"; then echo "  $name: running"; else echo "  $name: stopped"; fi
  done
  up "$API/api/health" && echo "  API health: ok" || echo "  API health: not answering"
  url=$(ts_url); echo "  public address: ${url:-none}"
}

case "${1:-}" in
  start) start ;;
  restart) restart ;;
  stop) stop ;;
  status) status ;;
  awake) case "${2:-}" in on) awake_on; echo "keeping the Mac awake (scripts/host.sh awake off to stop)";;
                          off) stop_pid awake; echo "the Mac may sleep again";;
                          *) echo "usage: scripts/host.sh awake on|off"; exit 2;; esac ;;
  *) sed -n 2,11p "$0"; exit 2 ;;
esac
