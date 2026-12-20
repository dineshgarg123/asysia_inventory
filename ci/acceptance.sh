#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
case "${1:-}" in
    15) export FRAPPE_REF=v15.131.0 ERP_REF=v15.129.0 PYTHON_VERSION=3.11 NODE_VERSION=22 DB_VERSION=10.11 ;;
    16) export FRAPPE_REF=v16.66.0 ERP_REF=v16.63.0 PYTHON_VERSION=3.14 NODE_VERSION=24 DB_VERSION=11.8 ;;
    *) echo "Usage: bash ci/acceptance.sh {15|16} [--check]" >&2; exit 2 ;;
esac
QA_ROOT="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
export QA_ROOT
nonce="$(python3 -c 'import secrets; print(secrets.token_hex(8))')"
[[ -n "$nonce" && -n "$QA_ROOT" ]]
project="asysia-qa-$1-$nonce"
compose=(docker compose --env-file /dev/null -p "$project" -f ci/docker/compose.yaml)
"${compose[@]}" config --quiet
if [[ "${2:-}" == --check ]]; then exit 0; fi
[[ $# == 1 ]] || exit 2
trap '"${compose[@]}" down --volumes --rmi local' EXIT
"${compose[@]}" build acceptance
"${compose[@]}" up -d --wait db redis
"${compose[@]}" run --rm -T --no-deps acceptance </dev/null
