#!/usr/bin/env bash
# The local gate: what CI runs, against throwaway PostgreSQL and Redis instances.
# Usage: bash scripts/gate.sh [backend] [cli] [frontend]   (default: all three)
# KYOKKI_PYTHON overrides the interpreter; otherwise backend/.venv of this checkout, then of the
# main checkout (worktrees have no .venv of their own).
set -euo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
main=$(dirname "$(git -C "$root" rev-parse --path-format=absolute --git-common-dir)")
stages=("$@")
[ ${#stages[@]} -gt 0 ] || stages=(backend cli frontend)

py=${KYOKKI_PYTHON:-}
for candidate in "$root/backend/.venv/bin/python" "$main/backend/.venv/bin/python"; do
  [ -n "$py" ] || { [ -x "$candidate" ] && py=$candidate; } || true
done

tmp=
cleanup() {
  [ -n "$tmp" ] || return 0
  [ ! -f "$tmp/pg/postmaster.pid" ] || "$pgbin/pg_ctl" -D "$tmp/pg" -m immediate stop >/dev/null || true
  [ ! -f "$tmp/redis.pid" ] || kill "$(cat "$tmp/redis.pid")" || true
  rm -rf "$tmp"
}
trap cleanup EXIT

free_port() { "$py" -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])'; }

start_services() {
  pgbin=$(ls -d /usr/lib/postgresql/*/bin 2>/dev/null | sort -V | tail -1)
  [ -n "$pgbin" ] && command -v redis-server >/dev/null || {
    echo "gate: PostgreSQL server binaries and redis-server are required" >&2; exit 1; }
  tmp=$(mktemp -d)
  echo gate >"$tmp/pw"
  "$pgbin/initdb" -D "$tmp/pg" -U kyokki -A scram-sha-256 --pwfile="$tmp/pw" -E UTF8 --locale=C.UTF-8 >/dev/null
  export POSTGRES_USER=kyokki POSTGRES_PASSWORD=gate POSTGRES_DB=kyokki
  export REDIS_HOST=127.0.0.1 KYOKKI_TEST_REQUIRE_DB=1
  local pgport redisport
  pgport=$(free_port)
  export POSTGRES_SERVER=127.0.0.1:$pgport
  "$pgbin/pg_ctl" -D "$tmp/pg" -w -l "$tmp/pg.log" \
    -o "-p $pgport -c listen_addresses=127.0.0.1 -c unix_socket_directories=$tmp -c fsync=off" start >/dev/null
  PGPASSWORD=gate "$pgbin/createdb" -h 127.0.0.1 -p "$pgport" -U kyokki kyokki
  redisport=$(free_port)
  export REDIS_PORT=$redisport
  redis-server --port "$redisport" --bind 127.0.0.1 --save '' --appendonly no --dir "$tmp" \
    --pidfile "$tmp/redis.pid" --daemonize yes >/dev/null
}

need_python() { [ -n "$py" ] || { echo "gate: no backend/.venv; run the install command in CLAUDE.md" >&2; exit 1; }; }

for stage in "${stages[@]}"; do
  echo "== gate: $stage"
  case $stage in
    backend)
      need_python
      start_services
      # From the root and uncached, as CI does: a cached pass hid a real failure once
      (cd "$root" && "$py" -m ruff check --no-cache backend && "$py" -m ruff format --no-cache --check backend)
      (
        cd "$root/backend"
        "$py" -m scripts.check_mypy_baseline
        "$py" -m scripts.check_vocabularies
        "$py" -m alembic upgrade head
        "$py" -m alembic check
        "$py" -m pytest
      )
      ;;
    cli)
      need_python
      (
        cd "$root"
        "$py" -m ruff check --no-cache cli
        "$py" -m ruff format --no-cache --check cli
        "$py" -m mypy --config-file cli/pyproject.toml cli/kyokki
        PYTHONPATH="$root/cli" "$py" -m pytest cli/tests -q
      )
      ;;
    frontend)
      (
        cd "$root/frontend"
        [ -d node_modules ] || npm ci
        npm run lint
        npx tsc --noEmit
        npm test -- --ci
        npm run build
      )
      ;;
    *) echo "gate: unknown stage '$stage'" >&2; exit 2 ;;
  esac
done
echo "gate: passed (${stages[*]})"
