#!/usr/bin/env python3
"""Stdio JSON-RPC 2.0 MCP server for My Garden.

Writes only newline-delimited JSON-RPC responses to stdout and logs errors
exclusively to stderr. Honors GARDEN_DATA_DIR and GARDEN_DB_PATH.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

# Ensure imports resolve even when launched from outside the repository root.
_REPO_DIR = Path(__file__).resolve().parent
if str(_REPO_DIR) not in sys.path:
    sys.path.insert(0, str(_REPO_DIR))

from garden_store import GardenStore  # noqa: E402
from mcp_tools import MCPServer  # noqa: E402


def _write_json_line(payload: Any) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _configure_stdio_utf8() -> None:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8")
            except Exception:
                pass


def run_stdio(server: MCPServer) -> int:
    """Read newline-delimited JSON-RPC messages from stdin and write responses to stdout."""
    while True:
        raw_line = sys.stdin.readline()
        if raw_line == "":
            break
        line = raw_line.strip()
        if not line:
            continue

        msg: Any = None
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            _write_json_line(
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": f"Parse error: {exc}"},
                }
            )
            continue

        try:
            response = server.handle_payload(msg)
        except Exception as exc:  # pragma: no cover - defensive guard
            print(f"[garden-mcp] error handling message: {exc}", file=sys.stderr, flush=True)
            if isinstance(msg, dict) and "id" in msg:
                _write_json_line(
                    {
                        "jsonrpc": "2.0",
                        "id": msg.get("id"),
                        "error": {"code": -32603, "message": f"Internal error: {exc}"},
                    }
                )
            continue

        if response is not None:
            _write_json_line(response)
    return 0


def main() -> int:
    _configure_stdio_utf8()
    parser = argparse.ArgumentParser(description="Run My Garden MCP server over stdio.")
    parser.add_argument("--data-dir", default=None, help="Override GARDEN_DATA_DIR")
    parser.add_argument("--db-path", default=None, help="Override GARDEN_DB_PATH")
    args = parser.parse_args()

    store = GardenStore(data_dir=args.data_dir, db_path=args.db_path)
    mcp = MCPServer(store)
    return run_stdio(mcp)


if __name__ == "__main__":
    raise SystemExit(main())
