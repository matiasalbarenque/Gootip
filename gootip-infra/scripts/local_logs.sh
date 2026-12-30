#!/usr/bin/env bash
set -euo pipefail

infra_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
compose=(docker compose --env-file "$infra_dir/local/postgres.env" -f "$infra_dir/compose.local.yaml")

if (( $# == 0 )); then
  set -- auth core
fi

for service in "$@"; do
  case "$service" in
    auth|core) compose+=(-f "$infra_dir/compose.$service.yaml") ;;
    *) printf 'Usage: %s [auth] [core]\n' "$0" >&2; exit 2 ;;
  esac
done

exec "${compose[@]}" logs --follow --tail 100 --timestamps "$@"
