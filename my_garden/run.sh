#!/bin/sh
set -eu

OPTIONS_FILE="/data/options.json"

if [ -f "$OPTIONS_FILE" ]; then
  eval "$(
    python3 - "$OPTIONS_FILE" <<'PY'
import json
import shlex
import sys

try:
    with open(sys.argv[1], "r", encoding="utf-8") as fh:
        opts = json.load(fh)
except Exception:
    opts = {}

if isinstance(opts, dict):
    token = str(opts.get("mcp_token") or "").strip()
    name = str(opts.get("garden_name") or "").strip()
else:
    token = ""
    name = ""

print(f"OPT_MCP_TOKEN={shlex.quote(token)}")
print(f"OPT_GARDEN_NAME={shlex.quote(name)}")
PY
  )"
  if [ -z "${GARDEN_MCP_TOKEN:-}" ] && [ -n "${OPT_MCP_TOKEN:-}" ]; then
    export GARDEN_MCP_TOKEN="$OPT_MCP_TOKEN"
  fi
  if [ -z "${GARDEN_NAME:-}" ] && [ -n "${OPT_GARDEN_NAME:-}" ]; then
    export GARDEN_NAME="$OPT_GARDEN_NAME"
  fi
fi

if [ -z "${GARDEN_DATA_DIR:-}" ]; then
  if [ -d "/config" ] && [ -w "/config" ]; then
    export GARDEN_DATA_DIR="/config"
  else
    export GARDEN_DATA_DIR="/data"
  fi
fi

mkdir -p "$GARDEN_DATA_DIR"

if [ -n "${GARDEN_MCP_TOKEN:-}" ]; then
  MCP_AUTH_STATUS="enabled"
else
  MCP_AUTH_STATUS="disabled (open)"
fi

echo "Starting My Garden App (data_dir=${GARDEN_DATA_DIR}, garden_name=${GARDEN_NAME:-My Garden}, mcp_auth=${MCP_AUTH_STATUS})"

exec python3 /app/server.py \
  --host 0.0.0.0 \
  --port 8080 \
  --data-dir "$GARDEN_DATA_DIR" \
  --no-open
