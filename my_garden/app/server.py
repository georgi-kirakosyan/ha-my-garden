#!/usr/bin/env python3
"""Local HTTP + SQLite REST & MCP server for My Garden Care Hub & Plant Catalog.

Zero external dependencies (Python 3 standard library only).
All structured data and media are managed via GardenStore and MCPServer.
"""

from __future__ import annotations

import argparse
import hmac
import http.server
import ipaddress
import json
import mimetypes
import os
import shutil
import socket
import socketserver
import sys
import threading
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any

from garden_store import GardenStore, decode_base64_image
from mcp_tools import MCPServer

ROOT = Path(__file__).resolve().parent
PAGE_ROUTES = {
    "/": "index.html",
    "/index.html": "index.html",
    "/tasks": "tasks.html",
    "/tasks.html": "tasks.html",
    "/shopping": "shopping.html",
    "/shopping.html": "shopping.html",
    "/guides": "guides.html",
    "/guides.html": "guides.html",
    "/catalog": "catalog.html",
    "/catalog.html": "catalog.html",
}
FORBIDDEN_EXTENSIONS = {
    ".db",
    ".db-wal",
    ".db-shm",
    ".db-journal",
    ".sqlite",
    ".sqlite3",
    ".py",
    ".pyc",
    ".pyo",
    ".md",
}
MAX_JSON_BYTES = 2 * 1024 * 1024
MAX_UPLOAD_JSON_BYTES = 30 * 1024 * 1024
DEFAULT_TRUSTED_PROXIES = frozenset({"172.30.32.2"})

MIME_OVERRIDES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".heic": "image/heic",
    ".svg": "image/svg+xml",
    ".gif": "image/gif",
}


class PayloadTooLargeError(ValueError):
    """Raised when an HTTP request body exceeds the route size limit."""


def _is_safe_rel_subpath(rel_subpath: str) -> bool:
    if not rel_subpath or "\x00" in rel_subpath or "\\" in rel_subpath:
        return False
    for part in rel_subpath.split("/"):
        if not part or part in (".", "..") or part.startswith("."):
            return False
    return Path(rel_subpath).suffix.lower() not in FORBIDDEN_EXTENSIONS


def _resolve_within_dir(base_dir: Path, rel_subpath: str) -> Path | None:
    base_resolved = base_dir.resolve()
    candidate = (base_resolved / rel_subpath).resolve()
    if not candidate.is_relative_to(base_resolved):
        return None
    if candidate.suffix.lower() in FORBIDDEN_EXTENSIONS:
        return None
    return candidate


def _coerce_bool(value: Any, field_name: str, default: bool | None = None) -> bool | None:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and not isinstance(value, bool) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        low = value.strip().lower()
        if low in ("true", "1", "yes"):
            return True
        if low in ("false", "0", "no"):
            return False
    raise ValueError(f"{field_name} must be a boolean")


def _resolve_trusted_proxies(trusted_proxies: set[str] | frozenset[str] | None = None) -> frozenset[str]:
    if trusted_proxies is not None:
        return frozenset(str(p).strip() for p in trusted_proxies if str(p).strip())
    raw_env = os.environ.get("GARDEN_TRUSTED_PROXIES", "").strip()
    if raw_env:
        return frozenset(p.strip() for p in raw_env.split(",") if p.strip())
    return DEFAULT_TRUSTED_PROXIES


class GardenHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        RequestHandlerClass: type[http.server.BaseHTTPRequestHandler],
        *,
        store: GardenStore,
        mcp_token: str = "",
        repo_root: Path = ROOT,
        trusted_proxies: set[str] | frozenset[str] | None = None,
        trust_loopback: bool = True,
    ) -> None:
        self.store = store
        self.mcp = MCPServer(store, allow_source_path=False)
        self.mcp_token = mcp_token.strip()
        self.repo_root = repo_root.resolve()
        self.trusted_proxies = _resolve_trusted_proxies(trusted_proxies)
        self.trust_loopback = trust_loopback
        super().__init__(server_address, RequestHandlerClass)


ThreadedHTTPServer = GardenHTTPServer


class GardenHandler(http.server.BaseHTTPRequestHandler):
    server_version = "MyGardenSQLite/2.0"
    server: GardenHTTPServer

    def log_message(self, fmt: str, *args: Any) -> None:
        # Keep console output concise
        pass

    def _send_json(
        self,
        payload: Any,
        status: int = 200,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def _send_empty(self, status: int = 202) -> None:
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def _send_error_json(
        self,
        status: int,
        message: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self._send_json({"error": message}, status=status, extra_headers=extra_headers)

    def _read_chunked_body(self, max_bytes: int) -> bytes:
        chunks: list[bytes] = []
        total_bytes = 0
        while True:
            size_line = self.rfile.readline(1024)
            if not size_line:
                raise ValueError("Incomplete chunked request body")
            if not size_line.endswith(b"\n"):
                raise ValueError("Invalid chunk header")
            size_token = size_line.split(b";", 1)[0].strip()
            if not size_token:
                raise ValueError("Invalid chunk size")
            try:
                chunk_size = int(size_token, 16)
            except ValueError as exc:
                raise ValueError("Invalid chunk size") from exc
            if chunk_size < 0:
                raise ValueError("Invalid chunk size")
            if chunk_size == 0:
                while True:
                    trailer = self.rfile.readline(4096)
                    if not trailer or trailer in (b"\r\n", b"\n"):
                        break
                break
            total_bytes += chunk_size
            if total_bytes > max_bytes:
                raise PayloadTooLargeError(f"Request body too large (limit {max_bytes} bytes)")
            data = self.rfile.read(chunk_size)
            if len(data) != chunk_size:
                raise ValueError("Incomplete chunked request body")
            crlf = self.rfile.readline(4)
            if crlf not in (b"\r\n", b"\n"):
                raise ValueError("Invalid chunk terminator")
            chunks.append(data)
        return b"".join(chunks)

    def _read_json_payload(
        self,
        *,
        max_bytes: int = MAX_JSON_BYTES,
        allow_list: bool = False,
        allow_empty: bool = True,
    ) -> Any:
        te = (self.headers.get("Transfer-Encoding") or "").lower()
        if "chunked" in te:
            raw = self._read_chunked_body(max_bytes)
            if not raw:
                if allow_empty:
                    return {}
                raise ValueError("Request body is required")
        else:
            raw_len = self.headers.get("Content-Length")
            if raw_len is None or raw_len.strip() == "":
                if allow_empty:
                    return {}
                raise ValueError("Request body is required")
            try:
                length = int(raw_len.strip())
            except ValueError as exc:
                raise ValueError("Invalid Content-Length header") from exc
            if length < 0:
                raise ValueError("Invalid Content-Length header")
            if length == 0:
                if allow_empty:
                    return {}
                raise ValueError("Request body is required")
            if length > max_bytes:
                raise PayloadTooLargeError(f"Request body too large (limit {max_bytes} bytes)")

            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError("Incomplete request body")

        data = json.loads(raw.decode("utf-8"))
        if isinstance(data, dict):
            return data
        if allow_list and isinstance(data, list):
            return data
        expected = "JSON object or array" if allow_list else "JSON object"
        raise ValueError(f"Expected {expected}")

    def _serve_resolved_file(self, resolved: Path, cache_control: str = "no-cache") -> None:
        if resolved.suffix.lower() in FORBIDDEN_EXTENSIONS:
            self.send_error(403, "Forbidden")
            return
        if not resolved.is_file():
            self.send_error(404, "Not Found")
            return
        suffix = resolved.suffix.lower()
        ctype = MIME_OVERRIDES.get(suffix)
        if not ctype:
            guessed, _ = mimetypes.guess_type(str(resolved))
            ctype = guessed or "application/octet-stream"

        try:
            with resolved.open("rb") as fh:
                size = os.fstat(fh.fileno()).st_size
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(size))
                self.send_header("Cache-Control", cache_control)
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                shutil.copyfileobj(fh, self.wfile)
        except FileNotFoundError:
            self.send_error(404, "Not Found")

    def _serve_media(self, kind: str, rel_subpath: str) -> None:
        if not _is_safe_rel_subpath(rel_subpath):
            self.send_error(403, "Forbidden")
            return

        data_base = self.server.store.data_dir / kind
        data_candidate = _resolve_within_dir(data_base, rel_subpath)
        if data_candidate is None:
            self.send_error(403, "Forbidden")
            return
        if data_candidate.is_file():
            self._serve_resolved_file(data_candidate, cache_control="public, max-age=3600")
            return

        repo_base = self.server.repo_root / kind
        if data_base.resolve() != repo_base.resolve():
            repo_candidate = _resolve_within_dir(repo_base, rel_subpath)
            if repo_candidate is None:
                self.send_error(403, "Forbidden")
                return
            if repo_candidate.is_file():
                self._serve_resolved_file(repo_candidate, cache_control="public, max-age=3600")
                return

        self.send_error(404, "Not Found")

    def _is_trusted_client(self) -> bool:
        raw_ip = str(self.client_address[0] if self.client_address else "").strip()
        if not raw_ip:
            return False
        try:
            ip = ipaddress.ip_address(raw_ip)
        except ValueError:
            return False
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        if self.server.trust_loopback and ip.is_loopback:
            return True
        return str(ip) in self.server.trusted_proxies

    def _require_app_auth(self) -> bool:
        if not self.server.mcp_token or self._is_trusted_client():
            return True
        return self._require_mcp_auth()

    def _is_mcp_origin_allowed(self) -> bool:
        origin = (self.headers.get("Origin") or "").strip()
        if not origin:
            return True
        parsed = urllib.parse.urlparse(origin)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
            return False
        if parsed.hostname.lower() in ("localhost", "127.0.0.1", "::1"):
            return True
        host_hdr = (self.headers.get("Host") or "").strip().lower()
        return bool(host_hdr and parsed.netloc.lower() == host_hdr)

    def _is_mcp_authorized(self) -> bool:
        expected = self.server.mcp_token
        if not expected:
            return True
        auth = self.headers.get("Authorization")
        if not auth:
            return False
        parts = auth.split(None, 1)
        if len(parts) != 2 or parts[0].lower() != "bearer":
            return False
        return hmac.compare_digest(parts[1].encode("utf-8"), expected.encode("utf-8"))

    def _require_mcp_auth(self) -> bool:
        if self._is_mcp_authorized():
            return True
        self._send_error_json(
            401,
            "Unauthorized",
            extra_headers={"WWW-Authenticate": "Bearer"},
        )
        return False

    def _handle_mcp_method_not_allowed(self) -> None:
        if not self._is_mcp_origin_allowed():
            self._send_error_json(403, "Forbidden origin")
            return
        if not self._require_mcp_auth():
            return
        self._send_error_json(
            405,
            "Method not allowed; use POST /mcp",
            extra_headers={"Allow": "POST"},
        )

    def _handle_mcp_post(self) -> None:
        if not self._is_mcp_origin_allowed():
            self._send_error_json(403, "Forbidden origin")
            return
        if not self._require_mcp_auth():
            return

        try:
            payload = self._read_json_payload(
                max_bytes=MAX_UPLOAD_JSON_BYTES,
                allow_list=True,
                allow_empty=False,
            )
        except PayloadTooLargeError as exc:
            self._send_error_json(413, str(exc))
            return
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self._send_json(
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": f"Parse error: {exc}"},
                },
                status=400,
            )
            return
        except ValueError as exc:
            self._send_json(
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32600, "message": f"Invalid Request: {exc}"},
                },
                status=400,
            )
            return

        try:
            response = self.server.mcp.handle_payload(payload)
        except Exception as exc:
            print(f"[garden-mcp] internal error: {exc}", file=sys.stderr, flush=True)
            req_id = payload.get("id") if isinstance(payload, dict) else None
            self._send_json(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32603, "message": "Internal server error"},
                },
                status=500,
            )
            return
        if response is None:
            self._send_empty(202)
            return
        self._send_json(response, status=200)

    def _path_parts(self, path: str) -> list[str]:
        return [urllib.parse.unquote(p) for p in path.split("/") if p]

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(parsed.path)

        if "\x00" in path or "\\" in path or ".." in path.split("/"):
            self.send_error(403, "Forbidden")
            return

        parts = self._path_parts(parsed.path)
        if parts == ["mcp"]:
            self._handle_mcp_method_not_allowed()
            return

        if parts == ["api", "health"]:
            store = self.server.store
            summary = store.get_summary()
            self._send_json(
                {
                    "status": "ok",
                    "db": store.db_path.name,
                    "plants": summary["counts"]["total_plants"],
                    "zones": summary["counts"]["total_zones"],
                }
            )
            return

        if not self._require_app_auth():
            return

        if path in PAGE_ROUTES:
            target = _resolve_within_dir(self.server.repo_root, PAGE_ROUTES[path])
            if target is None:
                self.send_error(403, "Forbidden")
                return
            self._serve_resolved_file(target, cache_control="no-cache")
            return

        if path.startswith("/static/"):
            sub = path[len("/static/"):]
            if not _is_safe_rel_subpath(sub):
                self.send_error(403, "Forbidden")
                return
            target = _resolve_within_dir(self.server.repo_root / "static", sub)
            if target is None:
                self.send_error(403, "Forbidden")
                return
            self._serve_resolved_file(target, cache_control="no-cache")
            return

        if path.startswith("/assets/"):
            self._serve_media("assets", path[len("/assets/"):])
            return

        if path.startswith("/photos/"):
            self._serve_media("photos", path[len("/photos/"):])
            return

        if path.startswith("/api/"):
            store = self.server.store
            qs = urllib.parse.parse_qs(parsed.query)

            if parts == ["api", "summary"]:
                self._send_json(store.get_summary())
                return

            if parts == ["api", "profile"]:
                self._send_json({"profile": store.get_profile()})
                return

            if parts == ["api", "zones"]:
                self._send_json({"zones": store.list_zones()})
                return

            if parts == ["api", "tasks"]:
                phase = qs.get("phase", [None])[0]
                done_raw = qs.get("done", [None])[0]
                try:
                    done = _coerce_bool(done_raw, "done", default=None)
                except ValueError as exc:
                    self._send_error_json(400, str(exc))
                    return
                self._send_json(store.list_tasks(phase=phase, done=done))
                return

            if parts == ["api", "shopping"]:
                category = qs.get("category", [None])[0]
                bought_raw = qs.get("bought", [None])[0]
                try:
                    bought = _coerce_bool(bought_raw, "bought", default=None)
                except ValueError as exc:
                    self._send_error_json(400, str(exc))
                    return
                self._send_json(store.list_shopping(category=category, bought=bought))
                return

            if parts == ["api", "guides"]:
                self._send_json(store.list_guides())
                return

            if len(parts) == 3 and parts[0] == "api" and parts[1] == "guides":
                guide = store.get_guide(parts[2])
                if guide is None:
                    self._send_error_json(404, "Guide not found")
                    return
                self._send_json({"guide": guide})
                return

            if parts == ["api", "care-log"]:
                plant_id = qs.get("plant_id", [None])[0]
                since = qs.get("since", [None])[0]
                until = qs.get("until", [None])[0]
                limit_raw = qs.get("limit", [None])[0]
                try:
                    limit = int(limit_raw) if limit_raw is not None else 100
                    self._send_json(store.list_care_log(plant_id=plant_id, since=since, until=until, limit=limit))
                except ValueError as exc:
                    self._send_error_json(400, str(exc))
                return

            if parts == ["api", "catalog"]:
                zone = qs.get("zone", qs.get("zone_id", [None]))[0]
                query = qs.get("q", qs.get("query", [""]))[0]
                self._send_json(store.list_catalog(zone_id=zone, query=query))
                return

            if len(parts) == 3 and parts[0] == "api" and parts[1] == "plants":
                plant = store.get_plant(parts[2])
                if plant is None:
                    self._send_error_json(404, "Plant not found")
                    return
                self._send_json({"plant": plant})
                return

            self._send_error_json(404, f"Unknown endpoint: {path}")
            return

        if Path(path).suffix.lower() in FORBIDDEN_EXTENSIONS or any(
            seg.startswith(".") for seg in path.split("/") if seg
        ):
            self.send_error(403, "Forbidden")
            return

        self.send_error(404, "Not Found")

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        parts = self._path_parts(parsed.path)

        if parts == ["mcp"]:
            self._handle_mcp_post()
            return

        if not self._require_app_auth():
            return

        is_upload_route = (
            parts == ["api", "plants"]
            or parts == ["api", "guides", "images"]
            or (
                len(parts) == 4 and parts[0] == "api" and parts[1] == "plants" and parts[3] == "photos"
            )
        )
        max_bytes = MAX_UPLOAD_JSON_BYTES if is_upload_route else MAX_JSON_BYTES

        try:
            body: dict[str, Any] = self._read_json_payload(max_bytes=max_bytes)
        except PayloadTooLargeError as exc:
            self._send_error_json(413, str(exc))
            return
        except Exception as exc:
            self._send_error_json(400, f"Invalid JSON: {exc}")
            return

        store = self.server.store

        try:
            if parts == ["api", "zones"]:
                zone = store.add_zone(body)
                self._send_json({"zone": zone}, status=201)
                return

            if parts == ["api", "guides"]:
                guide = store.upsert_guide(body)
                self._send_json({"guide": guide}, status=201)
                return

            if parts == ["api", "guides", "images"]:
                if body.get("source_path") is not None or "data_bytes" in body:
                    self._send_error_json(400, "Use content_base64 for HTTP guide image uploads")
                    return
                if body.get("content_base64") is None:
                    self._send_error_json(400, "content_base64 is required")
                    return
                data_bytes = decode_base64_image(str(body["content_base64"]))
                filename = str(body.get("filename") or "guide.jpg")
                saved = store.save_guide_image(data_bytes=data_bytes, filename=filename)
                self._send_json(saved, status=201)
                return

            if parts == ["api", "tasks"]:
                task = store.add_task(body)
                self._send_json({"task": task}, status=201)
                return

            if parts == ["api", "shopping"]:
                item = store.add_shopping_item(body)
                self._send_json({"item": item}, status=201)
                return

            if parts == ["api", "care-log"]:
                entry = store.add_care_log(body)
                self._send_json({"entry": entry}, status=201)
                return

            if parts == ["api", "plants"]:
                payload = dict(body)
                if "photo" in payload and payload["photo"] is not None:
                    photo_spec = payload["photo"]
                    if not isinstance(photo_spec, dict):
                        self._send_error_json(400, "photo must be an object")
                        return
                    if photo_spec.get("source_path") is not None or "data_bytes" in photo_spec:
                        self._send_error_json(400, "Use content_base64 for HTTP photo uploads")
                        return
                    if photo_spec.get("content_base64") is None:
                        self._send_error_json(400, "photo.content_base64 is required when photo is provided")
                        return
                if "refs" in payload and payload["refs"] is not None:
                    if not isinstance(payload["refs"], list) or any(
                        not isinstance(r, dict) for r in payload["refs"]
                    ):
                        self._send_error_json(400, "refs must be a list of objects")
                        return
                plant = store.add_plant(payload)
                self._send_json({"plant": plant}, status=201)
                return

            if len(parts) == 4 and parts[0] == "api" and parts[1] == "plants" and parts[3] == "photos":
                plant_id = parts[2]
                if body.get("source_path") is not None or "data_bytes" in body:
                    self._send_error_json(400, "Use content_base64 for HTTP photo uploads")
                    return
                if body.get("content_base64") is None:
                    self._send_error_json(400, "content_base64 is required")
                    return
                data_bytes = decode_base64_image(str(body["content_base64"]))
                if store.get_plant(plant_id) is None:
                    self._send_error_json(404, f"Plant not found: {plant_id}")
                    return
                filename = str(body.get("filename") or "photo.jpg")
                taken_date = str(body.get("taken_date") or "")
                caption = str(body.get("caption") or "")
                set_cover = bool(_coerce_bool(body.get("set_cover"), "set_cover", default=False))
                photo = store.add_plant_photo(
                    plant_id,
                    data_bytes=data_bytes,
                    filename=filename,
                    taken_date=taken_date,
                    caption=caption,
                    set_cover=set_cover,
                )
                plant = store.get_plant(plant_id)
                self._send_json({"photo": photo, "plant": plant}, status=201)
                return

            if len(parts) == 4 and parts[0] == "api" and parts[1] == "plants" and parts[3] == "refs":
                plant_id = parts[2]
                url = str(body.get("url") or "").strip()
                if not url:
                    self._send_error_json(400, "Reference URL is required")
                    return
                if store.get_plant(plant_id) is None:
                    self._send_error_json(404, f"Plant not found: {plant_id}")
                    return
                attr = (
                    str(body["attribution"])
                    if body.get("attribution") is not None
                    else str(body.get("attr") or "")
                ).strip()
                ref = store.add_plant_reference(plant_id, url, attr)
                plant = store.get_plant(plant_id)
                self._send_json({"ref": ref, "plant": plant}, status=201)
                return

            self._send_error_json(404, f"Unknown endpoint: {parsed.path}")
        except ValueError as exc:
            self._send_error_json(400, str(exc))

    def do_PUT(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        parts = self._path_parts(parsed.path)
        if parts == ["mcp"]:
            self._handle_mcp_method_not_allowed()
            return

        if not self._require_app_auth():
            return
        try:
            body: dict[str, Any] = self._read_json_payload(max_bytes=MAX_JSON_BYTES)
        except PayloadTooLargeError as exc:
            self._send_error_json(413, str(exc))
            return
        except Exception as exc:
            self._send_error_json(400, f"Invalid JSON: {exc}")
            return

        store = self.server.store
        try:
            if len(parts) == 3 and parts[0] == "api" and parts[1] == "guides":
                payload = dict(body)
                payload["id"] = parts[2]
                guide = store.upsert_guide(payload)
                self._send_json({"guide": guide})
                return
            self._send_error_json(404, f"Unknown endpoint: {parsed.path}")
        except ValueError as exc:
            self._send_error_json(400, str(exc))

    def do_PATCH(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        parts = self._path_parts(parsed.path)
        if parts == ["mcp"]:
            self._handle_mcp_method_not_allowed()
            return

        if not self._require_app_auth():
            return
        try:
            body: dict[str, Any] = self._read_json_payload(max_bytes=MAX_JSON_BYTES)
        except PayloadTooLargeError as exc:
            self._send_error_json(413, str(exc))
            return
        except Exception as exc:
            self._send_error_json(400, f"Invalid JSON: {exc}")
            return

        store = self.server.store

        try:
            if parts == ["api", "profile"]:
                profile = store.update_profile(body)
                self._send_json({"profile": profile})
                return

            if len(parts) == 3 and parts[0] == "api" and parts[1] == "zones":
                zone = store.update_zone(parts[2], body)
                if zone is None:
                    self._send_error_json(404, "Zone not found")
                    return
                self._send_json({"zone": zone})
                return

            if len(parts) == 3 and parts[0] == "api" and parts[1] == "tasks":
                try:
                    task_id = int(parts[2])
                except ValueError:
                    self._send_error_json(400, "Invalid task ID")
                    return
                task = store.update_task(task_id, body)
                if task is None:
                    self._send_error_json(404, "Task not found")
                    return
                self._send_json({"task": task})
                return

            if len(parts) == 3 and parts[0] == "api" and parts[1] == "shopping":
                try:
                    item_id = int(parts[2])
                except ValueError:
                    self._send_error_json(400, "Invalid item ID")
                    return
                item = store.update_shopping_item(item_id, body)
                if item is None:
                    self._send_error_json(404, "Item not found")
                    return
                self._send_json({"item": item})
                return

            if len(parts) == 3 and parts[0] == "api" and parts[1] == "plants":
                plant = store.update_plant(parts[2], body)
                if plant is None:
                    self._send_error_json(404, "Plant not found")
                    return
                self._send_json({"plant": plant})
                return

            if (
                len(parts) == 5
                and parts[0] == "api"
                and parts[1] == "plants"
                and parts[3] == "photos"
            ):
                plant_id = parts[2]
                try:
                    photo_id = int(parts[4])
                except ValueError:
                    self._send_error_json(400, "Invalid photo ID")
                    return
                if store.get_plant(plant_id) is None:
                    self._send_error_json(404, "Plant not found")
                    return
                patch_data = dict(body)
                for bool_key in ("is_cover", "set_cover"):
                    if bool_key in patch_data:
                        patch_data[bool_key] = bool(_coerce_bool(patch_data[bool_key], bool_key, default=False))
                photo = store.update_plant_photo(plant_id, photo_id, patch_data)
                if photo is None:
                    self._send_error_json(404, "Photo not found")
                    return
                plant = store.get_plant(plant_id)
                self._send_json({"photo": photo, "plant": plant})
                return

            if len(parts) == 3 and parts[0] == "api" and parts[1] == "care-log":
                try:
                    entry_id = int(parts[2])
                except ValueError:
                    self._send_error_json(400, "Invalid care log ID")
                    return
                entry = store.update_care_log(entry_id, body)
                if entry is None:
                    self._send_error_json(404, "Care log entry not found")
                    return
                self._send_json({"entry": entry})
                return

            self._send_error_json(404, f"Unknown endpoint: {parsed.path}")
        except ValueError as exc:
            self._send_error_json(400, str(exc))

    def do_DELETE(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        parts = self._path_parts(parsed.path)

        if parts == ["mcp"]:
            self._handle_mcp_method_not_allowed()
            return

        if not self._require_app_auth():
            return

        store = self.server.store

        if len(parts) == 3 and parts[0] == "api" and parts[1] == "zones":
            try:
                if not store.delete_zone(parts[2]):
                    self._send_error_json(404, "Zone not found")
                    return
            except ValueError as exc:
                self._send_error_json(400, str(exc))
                return
            self._send_json({"deleted": parts[2]})
            return

        if len(parts) == 3 and parts[0] == "api" and parts[1] == "guides":
            if not store.delete_guide(parts[2]):
                self._send_error_json(404, "Guide not found")
                return
            self._send_json({"deleted": parts[2]})
            return

        if len(parts) == 3 and parts[0] == "api" and parts[1] == "tasks":
            try:
                task_id = int(parts[2])
            except ValueError:
                self._send_error_json(400, "Invalid task ID")
                return
            if not store.delete_task(task_id):
                self._send_error_json(404, "Task not found")
                return
            self._send_json({"deleted": task_id})
            return

        if len(parts) == 3 and parts[0] == "api" and parts[1] == "shopping":
            try:
                item_id = int(parts[2])
            except ValueError:
                self._send_error_json(400, "Invalid item ID")
                return
            if not store.delete_shopping_item(item_id):
                self._send_error_json(404, "Item not found")
                return
            self._send_json({"deleted": item_id})
            return

        if len(parts) == 3 and parts[0] == "api" and parts[1] == "care-log":
            try:
                entry_id = int(parts[2])
            except ValueError:
                self._send_error_json(400, "Invalid care log ID")
                return
            if not store.delete_care_log(entry_id):
                self._send_error_json(404, "Care log entry not found")
                return
            self._send_json({"deleted": entry_id})
            return

        if len(parts) == 3 and parts[0] == "api" and parts[1] == "plants":
            plant_id = parts[2]
            if not store.delete_plant(plant_id):
                self._send_error_json(404, "Plant not found")
                return
            self._send_json({"deleted": plant_id})
            return

        if (
            len(parts) == 5
            and parts[0] == "api"
            and parts[1] == "plants"
            and parts[3] == "refs"
        ):
            plant_id = parts[2]
            try:
                ref_id = int(parts[4])
            except ValueError:
                self._send_error_json(400, "Invalid reference ID")
                return
            if not store.delete_plant_reference(plant_id, ref_id):
                self._send_error_json(404, "Reference not found")
                return
            plant = store.get_plant(plant_id)
            self._send_json({"deleted": ref_id, "plant": plant})
            return

        if (
            len(parts) == 5
            and parts[0] == "api"
            and parts[1] == "plants"
            and parts[3] == "photos"
        ):
            plant_id = parts[2]
            try:
                photo_id = int(parts[4])
            except ValueError:
                self._send_error_json(400, "Invalid photo ID")
                return
            if not store.delete_plant_photo(plant_id, photo_id):
                self._send_error_json(404, "Photo not found")
                return
            plant = store.get_plant(plant_id)
            self._send_json({"deleted": photo_id, "plant": plant})
            return

        self._send_error_json(404, f"Unknown endpoint: {parsed.path}")


def find_port(preferred: int, host: str = "127.0.0.1") -> int:
    for port in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, port))
                return port
            except OSError:
                continue
    return preferred


def create_server(
    host: str | None = None,
    port: int | None = None,
    store: GardenStore | None = None,
    mcp_token: str | None = None,
    trusted_proxies: set[str] | frozenset[str] | None = None,
    trust_loopback: bool = True,
) -> GardenHTTPServer:
    resolved_host = (host if host is not None else os.environ.get("GARDEN_HOST", "127.0.0.1")).strip() or "127.0.0.1"
    if port is None:
        env_port = os.environ.get("GARDEN_PORT", "").strip()
        resolved_port = int(env_port) if env_port else 8080
    else:
        resolved_port = int(port)
    resolved_store = store if store is not None else GardenStore()
    resolved_token = mcp_token if mcp_token is not None else os.environ.get("GARDEN_MCP_TOKEN", "")
    return GardenHTTPServer(
        (resolved_host, resolved_port),
        GardenHandler,
        store=resolved_store,
        mcp_token=resolved_token,
        repo_root=ROOT,
        trusted_proxies=trusted_proxies,
        trust_loopback=trust_loopback,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local My Garden SQLite web & MCP server.")
    parser.add_argument("--host", default=None, help="Host interface to bind (default: GARDEN_HOST or 127.0.0.1)")
    parser.add_argument("--port", type=int, default=None, help="Port to listen on (default: GARDEN_PORT or 8080)")
    parser.add_argument("--data-dir", default=None, help="Override GARDEN_DATA_DIR")
    parser.add_argument("--db-path", default=None, help="Override GARDEN_DB_PATH")
    parser.add_argument("--mcp-token", default=None, help="Override GARDEN_MCP_TOKEN")
    parser.add_argument("--no-open", action="store_true", help="Do not open browser automatically")
    args = parser.parse_args()

    host = (args.host if args.host is not None else os.environ.get("GARDEN_HOST", "127.0.0.1")).strip() or "127.0.0.1"
    env_port = os.environ.get("GARDEN_PORT", "").strip()
    if args.port is not None:
        port = args.port
    elif env_port:
        port = int(env_port)
    else:
        port = find_port(8080, host=host)

    store = GardenStore(data_dir=args.data_dir, db_path=args.db_path)
    mcp_token = args.mcp_token if args.mcp_token is not None else os.environ.get("GARDEN_MCP_TOKEN", "")
    httpd = create_server(host=host, port=port, store=store, mcp_token=mcp_token)

    actual_port = httpd.server_address[1]
    display_host = "127.0.0.1" if host in ("0.0.0.0", "::", "") else host
    url = f"http://{display_host}:{actual_port}/"

    print(f"My Garden Care Hub running at {url}", flush=True)
    print(f"SQLite database: {store.db_path}", flush=True)
    print(f"Data directory: {store.data_dir}", flush=True)
    print("Press Ctrl+C to stop.", flush=True)

    if not args.no_open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down My Garden server.")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
