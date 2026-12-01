"""Shared SQLite and media storage layer for My Garden."""

from __future__ import annotations

import base64
import binascii
import datetime
import json
import re
import secrets
import shutil
import sqlite3
import subprocess
import unicodedata
from pathlib import Path
from typing import Any

from db_init import default_profile, init_db, normalize_guide_link, resolve_paths, validate_safe_url

VALID_PHASES = {"now", "winter", "spring"}
VALID_SHOP_CATS = {"treatments", "tools", "soil", "other"}
VALID_GUIDE_TYPES = {"pruning_tabs", "pest_alert", "care_note"}
VALID_STATUSES = {
    "Confirmed",
    "High Confidence",
    "Medium-High",
    "Verify in Spring",
    "Seasonal Annual",
}
MAX_PHOTO_BYTES = 20 * 1024 * 1024  # 20 MB
THUMB_MAX_SIZE = 820

_HEIC_BRANDS = {
    b"heic",
    b"heix",
    b"hevc",
    b"hevx",
    b"heim",
    b"heis",
    b"hevm",
    b"hevs",
    b"mif1",
    b"msf1",
}
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATA_URL_PREFIX_RE = re.compile(r"^data:[^;]+;base64,", re.IGNORECASE)


def utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _extract_guide_media_paths(obj: Any) -> list[str]:
    """Recursively collect unique 'assets/guides/...' paths referenced in guide content."""
    found: list[str] = []
    seen: set[str] = set()

    def _walk(node: Any) -> None:
        if isinstance(node, dict):
            for v in node.values():
                _walk(v)
        elif isinstance(node, list):
            for item in node:
                _walk(item)
        elif isinstance(node, str):
            clean = node.strip().split("?", 1)[0].split("#", 1)[0].lstrip("/")
            if clean.startswith("assets/guides/") and clean not in seen:
                seen.add(clean)
                found.append(clean)

    _walk(obj)
    return found


def today_iso() -> str:
    return datetime.date.today().isoformat()


def slugify(text: str, default: str = "plant") -> str:
    normalized = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", normalized.lower()).strip("-")
    return slug or default


def detect_image_format(data: bytes) -> str | None:
    """Detect supported image container from magic header bytes."""
    if len(data) >= 4 and data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if len(data) >= 8 and data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if len(data) >= 12 and data[4:8] == b"ftyp" and data[8:12] in _HEIC_BRANDS:
        return "heic"
    return None


def decode_base64_image(raw_b64: str) -> bytes:
    """Decode base64 image payload (with optional data-URL header)."""
    cleaned = _DATA_URL_PREFIX_RE.sub("", str(raw_b64 or "").strip())
    if not cleaned:
        raise ValueError("Empty image payload")
    try:
        return base64.b64decode(cleaned, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(f"Invalid base64 image payload: {exc}") from exc


def _validate_filename_stem(filename: str) -> str:
    if not isinstance(filename, str) or "\x00" in filename:
        raise ValueError("Invalid filename")
    name = filename.strip()
    if not name:
        return "photo"
    if "/" in name or "\\" in name or ".." in name:
        raise ValueError("Invalid filename: path traversal is not allowed")
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).stem).strip("._")
    return (stem[:40] or "photo")


def _validate_iso_date(value: Any, field_name: str) -> str:
    if value is None:
        return today_iso()
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be in YYYY-MM-DD format")
    cleaned = value.strip()
    if not cleaned:
        return today_iso()
    if not _DATE_RE.match(cleaned):
        raise ValueError(f"{field_name} must be in YYYY-MM-DD format")
    try:
        datetime.date.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError(f"{field_name} must be in YYYY-MM-DD format") from exc
    return cleaned


def _validate_taken_date(taken_date: Any) -> str:
    return _validate_iso_date(taken_date, "taken_date")


def _validate_source_path(source_path: str, data_dir: Path) -> Path:
    if not isinstance(source_path, str) or "\x00" in source_path or not source_path.strip():
        raise ValueError("Invalid source_path")
    raw = source_path.strip()
    if ".." in re.split(r"[/\\]", raw):
        raise ValueError("Invalid source_path: path traversal ('..') is not allowed")
    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        resolved = (data_dir / candidate).resolve()
        if not resolved.is_relative_to(data_dir.resolve()):
            raise ValueError("Invalid source_path: escapes data directory")
    else:
        resolved = candidate.resolve()
    if not resolved.is_file():
        raise ValueError(f"Source photo file not found: {source_path}")
    if resolved.stat().st_size > MAX_PHOTO_BYTES:
        raise ValueError("Photo exceeds maximum size of 20 MB")
    return resolved


def _sips_dimensions(sips_bin: str, src_path: Path) -> tuple[int, int] | None:
    proc = subprocess.run(
        [sips_bin, "-g", "pixelWidth", "-g", "pixelHeight", str(src_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if proc.returncode != 0:
        return None
    w_match = re.search(r"pixelWidth:\s*(\d+)", proc.stdout)
    h_match = re.search(r"pixelHeight:\s*(\d+)", proc.stdout)
    if not (w_match and h_match):
        return None
    return int(w_match.group(1)), int(h_match.group(1))


def create_thumbnail(src_path: Path, thumb_path: Path, max_size: int = THUMB_MAX_SIZE) -> Path:
    """Create a thumbnail using Pillow -> macOS sips -> ImageMagick -> copy fallback.

    Returns the actual thumbnail Path written (preserving source suffix on raw copy fallback).
    """
    thumb_path.parent.mkdir(parents=True, exist_ok=True)

    # 1. Pillow (Linux containers / when installed)
    try:
        from PIL import Image, ImageOps  # type: ignore[import-not-found]
        try:
            import pillow_heif  # type: ignore[import-not-found]
            pillow_heif.register_heif_opener()
        except Exception:
            pass

        with Image.open(src_path) as img:
            transposed = ImageOps.exif_transpose(img)
            if transposed.mode in ("RGBA", "LA", "P"):
                rgba = transposed.convert("RGBA")
                bg = Image.new("RGB", rgba.size, (255, 255, 255))
                bg.paste(rgba, mask=rgba.split()[-1])
                rgb = bg
            elif transposed.mode != "RGB":
                rgb = transposed.convert("RGB")
            else:
                rgb = transposed
            resample = getattr(getattr(Image, "Resampling", Image), "LANCZOS")
            rgb.thumbnail((max_size, max_size), resample)
            rgb.save(thumb_path, format="JPEG", quality=86, optimize=True)
        if thumb_path.is_file() and thumb_path.stat().st_size > 0:
            return thumb_path
    except Exception:
        pass
    thumb_path.unlink(missing_ok=True)

    # 2. macOS sips
    sips_bin = "/usr/bin/sips" if Path("/usr/bin/sips").is_file() else shutil.which("sips")
    if sips_bin:
        try:
            dims = _sips_dimensions(sips_bin, src_path)
            cmd = [sips_bin, "-s", "format", "jpeg", "-s", "formatOptions", "86"]
            if dims is None or max(dims) > max_size:
                cmd.extend(["-Z", str(max_size)])
            cmd.extend([str(src_path), "--out", str(thumb_path)])
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            if proc.returncode == 0 and thumb_path.is_file() and thumb_path.stat().st_size > 0:
                return thumb_path
        except Exception:
            pass
        thumb_path.unlink(missing_ok=True)

    # 3. ImageMagick
    magick_bin = shutil.which("magick") or shutil.which("convert")
    if magick_bin:
        try:
            proc = subprocess.run(
                [
                    magick_bin,
                    str(src_path),
                    "-auto-orient",
                    "-thumbnail",
                    f"{max_size}x{max_size}>",
                    "-quality",
                    "86",
                    str(thumb_path),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            if proc.returncode == 0 and thumb_path.is_file() and thumb_path.stat().st_size > 0:
                return thumb_path
        except Exception:
            pass
        thumb_path.unlink(missing_ok=True)

    # 4. Safe copy fallback (keep actual extension if non-JPEG so MIME type matches bytes)
    thumb_path.unlink(missing_ok=True)
    fallback_path = thumb_path
    if src_path.suffix.lower() not in ("", ".jpg", ".jpeg"):
        fallback_path = thumb_path.with_suffix(src_path.suffix.lower())
    shutil.copy2(src_path, fallback_path)
    return fallback_path


class GardenStore:
    """Shared SQLite + photo storage backend for HTTP server and MCP tools."""

    def __init__(
        self,
        data_dir: Path | str | None = None,
        db_path: Path | str | None = None,
    ) -> None:
        self.data_dir, self.db_path = resolve_paths(data_dir=data_dir, db_path=db_path)
        init_db(db_path=self.db_path, data_dir=self.data_dir)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _sync_plant_cover(self, conn: sqlite3.Connection, plant_id: str) -> None:
        photos = conn.execute(
            """SELECT id, thumb_path, full_path, taken_date, caption, is_cover
               FROM plant_photos
               WHERE plant_id = ?
               ORDER BY is_cover DESC, sort_order ASC, id ASC""",
            (plant_id,),
        ).fetchall()
        now = utc_now_iso()
        if not photos:
            conn.execute(
                """UPDATE plants
                   SET local_thumb = NULL, local_full = NULL, updated_at = ?
                   WHERE id = ?""",
                (now, plant_id),
            )
            return

        cover = photos[0]
        conn.execute(
            "UPDATE plant_photos SET is_cover = CASE WHEN id = ? THEN 1 ELSE 0 END WHERE plant_id = ?",
            (cover["id"], plant_id),
        )
        plant_row = conn.execute("SELECT photo_label FROM plants WHERE id = ?", (plant_id,)).fetchone()
        photo_label = plant_row["photo_label"] if plant_row else ""
        if not photo_label or photo_label == "Photo needed":
            photo_label = cover["caption"] or cover["taken_date"] or "Garden photo"

        conn.execute(
            """UPDATE plants
               SET local_thumb = ?, local_full = ?, photo_label = ?, updated_at = ?
               WHERE id = ?""",
            (cover["thumb_path"], cover["full_path"], photo_label, now, plant_id),
        )

    def _cleanup_unreferenced_media(self, conn: sqlite3.Connection, rel_paths: list[str]) -> None:
        guide_contents = [r["content_json"] for r in conn.execute("SELECT content_json FROM guides")]
        data_root = self.data_dir.resolve()
        for rel in rel_paths:
            if not rel or not rel.startswith(("photos/", "assets/thumbs/", "assets/guides/")):
                continue
            in_photos = conn.execute(
                "SELECT 1 FROM plant_photos WHERE thumb_path = ? OR full_path = ? LIMIT 1",
                (rel, rel),
            ).fetchone()
            if in_photos:
                continue
            in_plants = conn.execute(
                "SELECT 1 FROM plants WHERE local_thumb = ? OR local_full = ? LIMIT 1",
                (rel, rel),
            ).fetchone()
            if in_plants:
                continue
            in_tasks = conn.execute(
                "SELECT 1 FROM tasks WHERE thumb = ? OR full_photo = ? LIMIT 1",
                (rel, rel),
            ).fetchone()
            if in_tasks:
                continue
            if any(rel in content for content in guide_contents):
                continue

            target = (self.data_dir / rel).resolve()
            if target.is_relative_to(data_root) and target.is_file():
                target.unlink()
                parent = target.parent
                photos_root = (self.data_dir / "photos").resolve()
                if parent != photos_root and parent.is_relative_to(photos_root):
                    try:
                        if not any(parent.iterdir()):
                            parent.rmdir()
                    except OSError:
                        pass

    def _attach_plant_relations(
        self,
        conn: sqlite3.Connection,
        plants: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        if not plants:
            return plants
        refs_by_plant: dict[str, list[dict[str, Any]]] = {}
        for r in conn.execute("SELECT id, plant_id, url, attribution FROM plant_refs ORDER BY sort_order, id"):
            refs_by_plant.setdefault(r["plant_id"], []).append(
                {"id": r["id"], "url": r["url"], "attr": r["attribution"]}
            )

        photos_by_plant: dict[str, list[dict[str, Any]]] = {}
        for r in conn.execute(
            """SELECT * FROM plant_photos
               ORDER BY is_cover DESC, sort_order ASC, id ASC"""
        ):
            photos_by_plant.setdefault(r["plant_id"], []).append(dict(r))

        for p in plants:
            p["refs"] = refs_by_plant.get(p["id"], [])
            p["photos"] = photos_by_plant.get(p["id"], [])
        return plants

    def _read_profile(self, conn: sqlite3.Connection) -> dict[str, str]:
        profile = {
            r["key"]: r["value"]
            for r in conn.execute("SELECT key, value FROM garden_profile")
        }
        defaults = default_profile()
        for key, fallback in defaults.items():
            if key not in profile or (key == "garden_name" and not str(profile[key]).strip()):
                profile[key] = fallback
        return profile

    def get_profile(self) -> dict[str, str]:
        conn = self._connect()
        try:
            return self._read_profile(conn)
        finally:
            conn.close()

    def update_profile(self, updates: dict[str, Any]) -> dict[str, str]:
        if not isinstance(updates, dict):
            raise ValueError("Profile updates must be an object")
        defaults = default_profile()
        conn = self._connect()
        try:
            with conn:
                for raw_key, raw_val in updates.items():
                    key = str(raw_key or "").strip()
                    if not key or len(key) > 64:
                        raise ValueError("Profile key must be a non-empty string (max 64 chars)")
                    if raw_val is None:
                        if key in defaults:
                            conn.execute(
                                "INSERT OR REPLACE INTO garden_profile (key, value) VALUES (?, ?)",
                                (key, ""),
                            )
                        else:
                            conn.execute("DELETE FROM garden_profile WHERE key = ?", (key,))
                    else:
                        conn.execute(
                            "INSERT OR REPLACE INTO garden_profile (key, value) VALUES (?, ?)",
                            (key, str(raw_val).strip()),
                        )
            return self._read_profile(conn)
        finally:
            conn.close()

    def get_summary(self) -> dict[str, Any]:
        conn = self._connect()
        try:
            profile = self._read_profile(conn)
            task_stats = conn.execute(
                """SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN done = 0 THEN 1 ELSE 0 END) AS open_count,
                    SUM(CASE WHEN done = 1 THEN 1 ELSE 0 END) AS done_count,
                    SUM(CASE WHEN done = 0 AND phase = 'now' THEN 1 ELSE 0 END) AS urgent_open
                   FROM tasks"""
            ).fetchone()
            shop_stats = conn.execute(
                """SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN bought = 0 THEN 1 ELSE 0 END) AS needed_count,
                    SUM(CASE WHEN bought = 1 THEN 1 ELSE 0 END) AS bought_count,
                    SUM(CASE WHEN bought = 0 AND when_needed = 'now' THEN 1 ELSE 0 END) AS grab_now
                   FROM shopping_items"""
            ).fetchone()
            plant_count = conn.execute("SELECT COUNT(*) FROM plants").fetchone()[0]
            photo_count = conn.execute("SELECT COUNT(*) FROM plant_photos").fetchone()[0]
            guide_count = conn.execute("SELECT COUNT(*) FROM guides").fetchone()[0]
            care_log_count = conn.execute("SELECT COUNT(*) FROM care_log").fetchone()[0]

            zones = [
                dict(r)
                for r in conn.execute(
                    """SELECT z.id, z.num, z.title, z.ru, z.description, COUNT(p.id) AS plant_count
                       FROM zones z
                       LEFT JOIN plants p ON p.zone_id = z.id
                       GROUP BY z.id
                       ORDER BY z.sort_order"""
                )
            ]
            urgent_tasks = [
                dict(r)
                for r in conn.execute(
                    """SELECT * FROM tasks
                       WHERE done = 0 AND phase = 'now'
                       ORDER BY id ASC
                       LIMIT 6"""
                )
            ]
            grab_now_shopping = [
                dict(r)
                for r in conn.execute(
                    """SELECT * FROM shopping_items
                       WHERE bought = 0
                       ORDER BY CASE when_needed WHEN 'now' THEN 0 WHEN 'winter' THEN 1 ELSE 2 END, id ASC
                       LIMIT 6"""
                )
            ]

            return {
                "db_file": self.db_path.name,
                "profile": profile,
                "counts": {
                    "total_tasks": task_stats["total"] or 0,
                    "open_tasks": task_stats["open_count"] or 0,
                    "done_tasks": task_stats["done_count"] or 0,
                    "urgent_tasks": task_stats["urgent_open"] or 0,
                    "total_shopping": shop_stats["total"] or 0,
                    "needed_shopping": shop_stats["needed_count"] or 0,
                    "bought_shopping": shop_stats["bought_count"] or 0,
                    "grab_now_shopping": shop_stats["grab_now"] or 0,
                    "total_plants": plant_count,
                    "total_photos": photo_count,
                    "total_zones": len(zones),
                    "total_guides": guide_count,
                    "care_log_count": care_log_count,
                },
                "zones": zones,
                "urgent_tasks": urgent_tasks,
                "grab_now_shopping": grab_now_shopping,
            }
        finally:
            conn.close()

    def list_zones(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            return [
                dict(r)
                for r in conn.execute(
                    """SELECT z.id, z.sort_order, z.num, z.title, z.ru, z.description,
                              COUNT(p.id) AS plant_count
                       FROM zones z
                       LEFT JOIN plants p ON p.zone_id = z.id
                       GROUP BY z.id
                       ORDER BY z.sort_order, z.id"""
                )
            ]
        finally:
            conn.close()

    def _unique_zone_slug(self, conn: sqlite3.Connection, title: str, requested_id: str | None = None) -> str:
        base = slugify(requested_id or title, default="zone")
        candidate = base
        idx = 2
        while conn.execute("SELECT 1 FROM zones WHERE id = ?", (candidate,)).fetchone():
            candidate = f"{base}-{idx}"
            idx += 1
        return candidate

    def add_zone(self, data: dict[str, Any]) -> dict[str, Any]:
        title = str(data.get("title") or "").strip()
        if not title:
            raise ValueError("Zone title is required")
        ru = str(data.get("ru") or "").strip()
        description = str(data.get("description") or "").strip()

        conn = self._connect()
        try:
            requested_id = str(data.get("id") or "").strip() or None
            zone_id = self._unique_zone_slug(conn, title, requested_id=requested_id)

            raw_sort = data.get("sort_order")
            if raw_sort is not None:
                if isinstance(raw_sort, bool) or not isinstance(raw_sort, int):
                    raise ValueError("sort_order must be an integer")
                sort_order = raw_sort
            else:
                sort_order = conn.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM zones").fetchone()[0]

            num = str(data.get("num") or "").strip() or f"{sort_order:02d}"
            with conn:
                conn.execute(
                    """INSERT INTO zones (id, sort_order, num, title, ru, description)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (zone_id, sort_order, num, title, ru, description),
                )
            row = conn.execute(
                """SELECT z.id, z.sort_order, z.num, z.title, z.ru, z.description, 0 AS plant_count
                   FROM zones z WHERE z.id = ?""",
                (zone_id,),
            ).fetchone()
            return dict(row)
        finally:
            conn.close()

    def update_zone(self, zone_id: str, data: dict[str, Any]) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            existing = conn.execute("SELECT * FROM zones WHERE id = ?", (zone_id,)).fetchone()
            if not existing:
                return None

            updates: dict[str, Any] = {}
            if "title" in data:
                title_val = str(data["title"] or "").strip()
                if not title_val:
                    raise ValueError("Zone title cannot be empty")
                updates["title"] = title_val
            for field in ("ru", "num", "description"):
                if field in data:
                    updates[field] = str(data[field] or "").strip()
            if "sort_order" in data:
                raw_sort = data["sort_order"]
                if isinstance(raw_sort, bool) or not isinstance(raw_sort, int):
                    raise ValueError("sort_order must be an integer")
                updates["sort_order"] = raw_sort

            if updates:
                cols = ", ".join(f"{k} = ?" for k in updates)
                vals = list(updates.values()) + [zone_id]
                with conn:
                    conn.execute(f"UPDATE zones SET {cols} WHERE id = ?", vals)

            row = conn.execute(
                """SELECT z.id, z.sort_order, z.num, z.title, z.ru, z.description,
                          COUNT(p.id) AS plant_count
                   FROM zones z
                   LEFT JOIN plants p ON p.zone_id = z.id
                   WHERE z.id = ?
                   GROUP BY z.id""",
                (zone_id,),
            ).fetchone()
            return dict(row)
        finally:
            conn.close()

    def delete_zone(self, zone_id: str) -> bool:
        conn = self._connect()
        try:
            existing = conn.execute("SELECT id FROM zones WHERE id = ?", (zone_id,)).fetchone()
            if not existing:
                return False
            plant_count = conn.execute(
                "SELECT COUNT(*) FROM plants WHERE zone_id = ?", (zone_id,)
            ).fetchone()[0]
            if plant_count > 0:
                raise ValueError(
                    f"Cannot delete zone '{zone_id}' while {plant_count} plant(s) are assigned to it; "
                    "reassign or delete those plants first"
                )
            with conn:
                cur = conn.execute("DELETE FROM zones WHERE id = ?", (zone_id,))
            return cur.rowcount > 0
        finally:
            conn.close()

    def list_catalog(self, zone_id: str | None = None, query: str = "") -> dict[str, Any]:
        conn = self._connect()
        try:
            zones = [dict(r) for r in conn.execute("SELECT * FROM zones ORDER BY sort_order")]
            plants = [dict(r) for r in conn.execute("SELECT * FROM plants ORDER BY sort_order, id")]
            self._attach_plant_relations(conn, plants)

            zone_filter = str(zone_id or "").strip()
            if zone_filter and zone_filter != "all":
                plants = [p for p in plants if p["zone_id"] == zone_filter]

            q = str(query or "").strip().lower()
            if q:
                plants = [
                    p
                    for p in plants
                    if q
                    in " ".join(
                        (p.get(field) or "")
                        for field in (
                            "name",
                            "ru",
                            "sci",
                            "zone_label",
                            "order_label",
                            "photo_label",
                            "notes",
                            "status",
                        )
                    ).lower()
                ]
            return {"zones": zones, "plants": plants}
        finally:
            conn.close()

    def get_plant(self, plant_id: str) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM plants WHERE id = ?", (plant_id,)).fetchone()
            if not row:
                return None
            plant = dict(row)
            self._attach_plant_relations(conn, [plant])
            return plant
        finally:
            conn.close()

    def _unique_plant_slug(self, conn: sqlite3.Connection, name: str, requested_id: str | None = None) -> str:
        base = slugify(requested_id or name, default="plant")
        candidate = base
        idx = 2
        while conn.execute("SELECT 1 FROM plants WHERE id = ?", (candidate,)).fetchone():
            candidate = f"{base}-{idx}"
            idx += 1
        return candidate

    def _prepare_photo_inputs(
        self,
        *,
        data_bytes: bytes | None = None,
        source_path: str | None = None,
        filename: str = "photo.jpg",
        taken_date: str = "",
    ) -> tuple[bytes, str, str, str]:
        if source_path is not None:
            resolved_src = _validate_source_path(source_path, self.data_dir)
            if filename == "photo.jpg":
                filename = resolved_src.name
        else:
            resolved_src = None

        stem = _validate_filename_stem(filename)
        norm_date = _validate_taken_date(taken_date)

        if data_bytes is not None:
            raw_bytes = bytes(data_bytes)
        elif resolved_src is not None:
            raw_bytes = resolved_src.read_bytes()
        else:
            raise ValueError("Either data_bytes or source_path is required")

        if not raw_bytes:
            raise ValueError("Photo payload is empty")
        if len(raw_bytes) > MAX_PHOTO_BYTES:
            raise ValueError("Photo exceeds maximum size of 20 MB")

        ext = detect_image_format(raw_bytes)
        if ext is None:
            raise ValueError("Unsupported or invalid image file (allowed: JPEG, PNG, WebP, HEIC)")

        return raw_bytes, stem, ext, norm_date

    def _write_and_insert_photo(
        self,
        conn: sqlite3.Connection,
        plant_id: str,
        *,
        raw_bytes: bytes,
        stem: str,
        ext: str,
        taken_date: str,
        caption: str,
        set_cover: bool,
    ) -> dict[str, Any]:
        photos_dir = self.data_dir / "photos" / taken_date
        thumbs_dir = self.data_dir / "assets" / "thumbs"
        photos_dir.mkdir(parents=True, exist_ok=True)
        thumbs_dir.mkdir(parents=True, exist_ok=True)

        while True:
            token = f"{datetime.datetime.now().strftime('%H%M%S')}_{secrets.token_hex(3)}"
            full_rel = f"photos/{taken_date}/{plant_id}_{stem}_{token}.{ext}"
            thumb_rel = f"assets/thumbs/{plant_id}_{stem}_{token}.jpg"
            full_abs = self.data_dir / full_rel
            thumb_abs = self.data_dir / thumb_rel
            if not full_abs.exists() and not thumb_abs.exists():
                break

        written_thumb: Path | None = None
        try:
            full_abs.write_bytes(raw_bytes)
            written_thumb = create_thumbnail(full_abs, thumb_abs, max_size=THUMB_MAX_SIZE)
            actual_thumb_rel = written_thumb.relative_to(self.data_dir.resolve()).as_posix()

            has_existing = (
                conn.execute(
                    "SELECT COUNT(*) FROM plant_photos WHERE plant_id = ?",
                    (plant_id,),
                ).fetchone()[0]
                > 0
            )
            make_cover = bool(set_cover) or (not has_existing)
            next_sort = (
                conn.execute(
                    "SELECT COALESCE(MAX(sort_order), 0) + 1 FROM plant_photos WHERE plant_id = ?",
                    (plant_id,),
                ).fetchone()[0]
            )
            if make_cover:
                conn.execute("UPDATE plant_photos SET is_cover = 0 WHERE plant_id = ?", (plant_id,))

            cur = conn.execute(
                """INSERT INTO plant_photos (
                    plant_id, sort_order, thumb_path, full_path, taken_date, caption, is_cover
                   ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    plant_id,
                    next_sort,
                    actual_thumb_rel,
                    full_rel,
                    taken_date,
                    str(caption or "").strip(),
                    1 if make_cover else 0,
                ),
            )
            self._sync_plant_cover(conn, plant_id)
            row = conn.execute("SELECT * FROM plant_photos WHERE id = ?", (cur.lastrowid,)).fetchone()
            return dict(row)
        except Exception:
            if full_abs.is_file():
                full_abs.unlink(missing_ok=True)
            if written_thumb is not None and written_thumb.is_file():
                written_thumb.unlink(missing_ok=True)
            elif thumb_abs.is_file():
                thumb_abs.unlink(missing_ok=True)
            raise

    def add_plant(self, data: dict[str, Any]) -> dict[str, Any]:
        name = str(data.get("name") or "").strip()
        if not name:
            raise ValueError("Plant name is required")

        zone_id = str(data.get("zone_id") or "").strip()
        if not zone_id:
            raise ValueError("zone_id is required")

        status = str(data.get("status") or "Verify in Spring").strip() or "Verify in Spring"
        if status not in VALID_STATUSES:
            raise ValueError(f"Invalid status: {status!r}")

        ru = str(data.get("ru") or "").strip()
        sci = str(data.get("sci") or "").strip()
        order_label = str(data.get("order_label") or "").strip()
        notes = str(data.get("notes") or "").strip()
        wiki = str(data.get("wiki") or "").strip()
        if wiki:
            wiki = validate_safe_url(wiki, "wiki", allow_relative=False) or ""
        photo_label = str(data.get("photo_label") or "").strip()

        # Pre-validate optional reference URL(s)
        refs_to_add: list[tuple[str, str]] = []
        ref_url = str(data.get("ref_url") or data.get("reference_url") or "").strip()
        if ref_url:
            if not ref_url.startswith(("http://", "https://")):
                raise ValueError("Reference URL must start with http:// or https://")
            ref_attr = str(data.get("ref_attr") or data.get("reference_attr") or "").strip()
            refs_to_add.append((ref_url, ref_attr))
        if isinstance(data.get("refs"), list):
            for r in data["refs"]:
                if isinstance(r, dict) and str(r.get("url") or "").strip():
                    u = str(r["url"]).strip()
                    if not u.startswith(("http://", "https://")):
                        raise ValueError("Reference URL must start with http:// or https://")
                    refs_to_add.append((u, str(r.get("attr") or r.get("attribution") or "").strip()))

        # Pre-validate optional initial photo before writing anything to DB/disk
        prepared_photo: tuple[bytes, str, str, str, str] | None = None
        photo_spec = data.get("photo")
        if isinstance(photo_spec, dict) and (
            photo_spec.get("data_bytes") is not None
            or photo_spec.get("content_base64") is not None
            or photo_spec.get("source_path") is not None
        ):
            p_bytes = photo_spec.get("data_bytes")
            if p_bytes is None and photo_spec.get("content_base64") is not None:
                p_bytes = decode_base64_image(str(photo_spec["content_base64"]))
            raw_bytes, stem, ext, norm_date = self._prepare_photo_inputs(
                data_bytes=p_bytes,
                source_path=photo_spec.get("source_path"),
                filename=str(photo_spec.get("filename") or "photo.jpg"),
                taken_date=str(photo_spec.get("taken_date") or ""),
            )
            prepared_photo = (
                raw_bytes,
                stem,
                ext,
                norm_date,
                str(photo_spec.get("caption") or "").strip(),
            )

        conn = self._connect()
        try:
            zone_row = conn.execute("SELECT id, title FROM zones WHERE id = ?", (zone_id,)).fetchone()
            if not zone_row:
                raise ValueError(f"Unknown zone_id: {zone_id!r}")
            zone_label = str(data.get("zone_label") or "").strip() or zone_row["title"]

            requested_id = str(data.get("id") or "").strip() or None
            plant_id = self._unique_plant_slug(conn, name, requested_id=requested_id)
            raw_sort = data.get("sort_order")
            if raw_sort is not None:
                if isinstance(raw_sort, bool) or not isinstance(raw_sort, int):
                    raise ValueError("sort_order must be an integer")
                next_sort = raw_sort
            else:
                next_sort = conn.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM plants").fetchone()[0]
            if not photo_label and prepared_photo is not None:
                photo_label = prepared_photo[4] or prepared_photo[3]

            with conn:
                conn.execute(
                    """INSERT INTO plants (
                        id, sort_order, zone_id, zone_label, order_label, name, ru, sci,
                        status, photo_label, local_thumb, local_full, notes, wiki, updated_at
                       ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?, ?)""",
                    (
                        plant_id,
                        next_sort,
                        zone_id,
                        zone_label,
                        order_label,
                        name,
                        ru,
                        sci,
                        status,
                        photo_label or "Photo needed",
                        notes,
                        wiki,
                        utc_now_iso(),
                    ),
                )
                for idx, (u, attr) in enumerate(refs_to_add, start=1):
                    conn.execute(
                        """INSERT INTO plant_refs (plant_id, sort_order, url, attribution)
                           VALUES (?, ?, ?, ?)""",
                        (plant_id, idx, u, attr),
                    )
                if prepared_photo is not None:
                    raw_bytes, stem, ext, norm_date, caption = prepared_photo
                    self._write_and_insert_photo(
                        conn,
                        plant_id,
                        raw_bytes=raw_bytes,
                        stem=stem,
                        ext=ext,
                        taken_date=norm_date,
                        caption=caption,
                        set_cover=True,
                    )

            plant = conn.execute("SELECT * FROM plants WHERE id = ?", (plant_id,)).fetchone()
            out = dict(plant)
            self._attach_plant_relations(conn, [out])
            return out
        finally:
            conn.close()

    def update_plant(self, plant_id: str, data: dict[str, Any]) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            existing = conn.execute("SELECT * FROM plants WHERE id = ?", (plant_id,)).fetchone()
            if not existing:
                return None

            updates: dict[str, Any] = {}
            if "name" in data:
                name_val = str(data["name"] or "").strip()
                if not name_val:
                    raise ValueError("Plant name cannot be empty")
                updates["name"] = name_val

            if "status" in data:
                status_val = str(data["status"] or "").strip()
                if not status_val or status_val not in VALID_STATUSES:
                    raise ValueError(f"Invalid status: {status_val!r}")
                updates["status"] = status_val

            if "zone_id" in data:
                zone_val = str(data["zone_id"] or "").strip()
                zone_row = conn.execute("SELECT id, title FROM zones WHERE id = ?", (zone_val,)).fetchone()
                if not zone_row:
                    raise ValueError(f"Unknown zone_id: {zone_val!r}")
                updates["zone_id"] = zone_val
                if "zone_label" not in data:
                    updates["zone_label"] = zone_row["title"]

            for field in ("ru", "sci", "zone_label", "order_label", "photo_label", "notes", "wiki"):
                if field in data:
                    val = str(data[field] or "").strip()
                    if field == "wiki" and val:
                        val = validate_safe_url(val, "wiki", allow_relative=False) or ""
                    updates[field] = val

            if "sort_order" in data:
                raw_sort = data["sort_order"]
                if isinstance(raw_sort, bool) or not isinstance(raw_sort, int):
                    raise ValueError("sort_order must be an integer")
                updates["sort_order"] = raw_sort

            if updates:
                updates["updated_at"] = utc_now_iso()
                cols = ", ".join(f"{k} = ?" for k in updates)
                vals = list(updates.values()) + [plant_id]
                with conn:
                    conn.execute(f"UPDATE plants SET {cols} WHERE id = ?", vals)

            row = conn.execute("SELECT * FROM plants WHERE id = ?", (plant_id,)).fetchone()
            out = dict(row)
            self._attach_plant_relations(conn, [out])
            return out
        finally:
            conn.close()

    def delete_plant(self, plant_id: str) -> bool:
        conn = self._connect()
        try:
            existing = conn.execute("SELECT id FROM plants WHERE id = ?", (plant_id,)).fetchone()
            if not existing:
                return False
            photo_rows = conn.execute(
                "SELECT thumb_path, full_path FROM plant_photos WHERE plant_id = ?",
                (plant_id,),
            ).fetchall()
            media_paths = [p for r in photo_rows for p in (r["thumb_path"], r["full_path"]) if p]

            with conn:
                conn.execute("DELETE FROM plants WHERE id = ?", (plant_id,))
            self._cleanup_unreferenced_media(conn, media_paths)
            return True
        finally:
            conn.close()

    def add_plant_photo(
        self,
        plant_id: str,
        *,
        data_bytes: bytes | None = None,
        source_path: str | None = None,
        filename: str = "photo.jpg",
        taken_date: str = "",
        caption: str = "",
        set_cover: bool = False,
    ) -> dict[str, Any]:
        raw_bytes, stem, ext, norm_date = self._prepare_photo_inputs(
            data_bytes=data_bytes,
            source_path=source_path,
            filename=filename,
            taken_date=taken_date,
        )
        conn = self._connect()
        try:
            exists = conn.execute("SELECT id FROM plants WHERE id = ?", (plant_id,)).fetchone()
            if not exists:
                raise ValueError(f"Plant not found: {plant_id}")
            with conn:
                return self._write_and_insert_photo(
                    conn,
                    plant_id,
                    raw_bytes=raw_bytes,
                    stem=stem,
                    ext=ext,
                    taken_date=norm_date,
                    caption=caption,
                    set_cover=set_cover,
                )
        finally:
            conn.close()

    def set_cover_photo(self, plant_id: str, photo_id: int) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            target = conn.execute(
                "SELECT * FROM plant_photos WHERE id = ? AND plant_id = ?",
                (photo_id, plant_id),
            ).fetchone()
            if not target:
                return None
            with conn:
                conn.execute(
                    "UPDATE plant_photos SET is_cover = CASE WHEN id = ? THEN 1 ELSE 0 END WHERE plant_id = ?",
                    (photo_id, plant_id),
                )
                self._sync_plant_cover(conn, plant_id)
                row = conn.execute("SELECT * FROM plant_photos WHERE id = ?", (photo_id,)).fetchone()
            return dict(row)
        finally:
            conn.close()

    def update_plant_photo(self, plant_id: str, photo_id: int, data: dict[str, Any]) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            existing = conn.execute(
                "SELECT * FROM plant_photos WHERE id = ? AND plant_id = ?",
                (photo_id, plant_id),
            ).fetchone()
            if not existing:
                return None

            updates: dict[str, Any] = {}
            if "caption" in data:
                updates["caption"] = str(data["caption"] or "").strip()
            if "taken_date" in data:
                raw_val = data["taken_date"]
                if raw_val is not None and not isinstance(raw_val, str):
                    raise ValueError("taken_date must be in YYYY-MM-DD format")
                raw_date = (raw_val or "").strip()
                updates["taken_date"] = _validate_taken_date(raw_date) if raw_date else ""
            if "sort_order" in data:
                raw_sort = data["sort_order"]
                if isinstance(raw_sort, bool) or not isinstance(raw_sort, int):
                    raise ValueError("sort_order must be an integer")
                updates["sort_order"] = raw_sort

            make_cover = bool(data.get("is_cover") or data.get("set_cover"))

            with conn:
                if updates:
                    cols = ", ".join(f"{k} = ?" for k in updates)
                    vals = list(updates.values()) + [photo_id, plant_id]
                    conn.execute(
                        f"UPDATE plant_photos SET {cols} WHERE id = ? AND plant_id = ?",
                        vals,
                    )
                if make_cover:
                    conn.execute(
                        "UPDATE plant_photos SET is_cover = CASE WHEN id = ? THEN 1 ELSE 0 END WHERE plant_id = ?",
                        (photo_id, plant_id),
                    )
                self._sync_plant_cover(conn, plant_id)
                row = conn.execute("SELECT * FROM plant_photos WHERE id = ?", (photo_id,)).fetchone()
            return dict(row)
        finally:
            conn.close()

    def delete_plant_photo(self, plant_id: str, photo_id: int) -> bool:
        conn = self._connect()
        try:
            existing = conn.execute(
                "SELECT thumb_path, full_path FROM plant_photos WHERE id = ? AND plant_id = ?",
                (photo_id, plant_id),
            ).fetchone()
            if not existing:
                return False
            media_paths = [p for p in (existing["thumb_path"], existing["full_path"]) if p]

            with conn:
                conn.execute(
                    "DELETE FROM plant_photos WHERE id = ? AND plant_id = ?",
                    (photo_id, plant_id),
                )
                self._sync_plant_cover(conn, plant_id)
            self._cleanup_unreferenced_media(conn, media_paths)
            return True
        finally:
            conn.close()

    def add_plant_reference(self, plant_id: str, url: str, attribution: str = "") -> dict[str, Any]:
        clean_url = str(url or "").strip()
        if not clean_url.startswith(("http://", "https://")):
            raise ValueError("Reference URL must start with http:// or https://")
        clean_attr = str(attribution or "").strip()

        conn = self._connect()
        try:
            exists = conn.execute("SELECT id FROM plants WHERE id = ?", (plant_id,)).fetchone()
            if not exists:
                raise ValueError(f"Plant not found: {plant_id}")
            with conn:
                next_sort = conn.execute(
                    "SELECT COALESCE(MAX(sort_order), 0) + 1 FROM plant_refs WHERE plant_id = ?",
                    (plant_id,),
                ).fetchone()[0]
                cur = conn.execute(
                    """INSERT INTO plant_refs (plant_id, sort_order, url, attribution)
                       VALUES (?, ?, ?, ?)""",
                    (plant_id, next_sort, clean_url, clean_attr),
                )
                row = conn.execute("SELECT * FROM plant_refs WHERE id = ?", (cur.lastrowid,)).fetchone()
            out = dict(row)
            out["attr"] = out["attribution"]
            return out
        finally:
            conn.close()

    def delete_plant_reference(self, plant_id: str, ref_id: int) -> bool:
        conn = self._connect()
        try:
            with conn:
                cur = conn.execute(
                    "DELETE FROM plant_refs WHERE id = ? AND plant_id = ?",
                    (ref_id, plant_id),
                )
            return cur.rowcount > 0
        finally:
            conn.close()

    def list_guides(self) -> dict[str, Any]:
        conn = self._connect()
        try:
            guides = []
            for r in conn.execute("SELECT * FROM guides ORDER BY sort_order, id"):
                g = dict(r)
                g["content"] = json.loads(g.pop("content_json"))
                guides.append(g)
            return {"guides": guides}
        finally:
            conn.close()

    def get_guide(self, guide_id: str) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM guides WHERE id = ?", (guide_id,)).fetchone()
            if not row:
                return None
            g = dict(row)
            g["content"] = json.loads(g.pop("content_json"))
            return g
        finally:
            conn.close()

    def upsert_guide(self, data: dict[str, Any]) -> dict[str, Any]:
        title = str(data.get("title") or "").strip()
        if not title:
            raise ValueError("Guide title is required")

        guide_type = str(data.get("guide_type") or "care_note").strip() or "care_note"
        if guide_type not in VALID_GUIDE_TYPES:
            raise ValueError(f"Invalid guide_type: {guide_type!r} (expected one of {sorted(VALID_GUIDE_TYPES)})")

        subtitle = str(data.get("subtitle") or "").strip()
        timing = str(data.get("timing") or "").strip()
        badge = str(data.get("badge") or "").strip()
        plant_id = str(data.get("plant_id") or "").strip() or None

        raw_content = data.get("content")
        if raw_content is None:
            content: dict[str, Any] = {}
        elif isinstance(raw_content, dict):
            content = dict(raw_content)
        else:
            raise ValueError("content must be a JSON object")

        for url_key in ("image", "thumb", "full"):
            if url_key in content and content[url_key] is not None:
                content[url_key] = validate_safe_url(
                    content[url_key], f"content.{url_key}", allow_relative=True
                )
        if isinstance(content.get("tabs"), list):
            validated_tabs: list[Any] = []
            for tab in content["tabs"]:
                if isinstance(tab, dict):
                    tab_copy = dict(tab)
                    for tab_url_key in ("annotated", "original", "original_alt"):
                        if tab_url_key in tab_copy and tab_copy[tab_url_key] is not None:
                            tab_copy[tab_url_key] = validate_safe_url(
                                tab_copy[tab_url_key],
                                f"content.tabs[].{tab_url_key}",
                                allow_relative=True,
                            )
                    validated_tabs.append(tab_copy)
                else:
                    validated_tabs.append(tab)
            content["tabs"] = validated_tabs

        raw_id = str(data.get("id") or "").strip()
        guide_id = slugify(raw_id or title, default="guide")

        conn = self._connect()
        try:
            if plant_id:
                if not conn.execute("SELECT 1 FROM plants WHERE id = ?", (plant_id,)).fetchone():
                    raise ValueError(f"Unknown plant_id: {plant_id!r}")

            existing = conn.execute(
                "SELECT sort_order, content_json FROM guides WHERE id = ?",
                (guide_id,),
            ).fetchone()
            old_paths = (
                _extract_guide_media_paths(json.loads(existing["content_json"]))
                if existing is not None
                else []
            )
            raw_sort = data.get("sort_order")
            if raw_sort is not None:
                if isinstance(raw_sort, bool) or not isinstance(raw_sort, int):
                    raise ValueError("sort_order must be an integer")
                sort_order = raw_sort
            elif existing is not None:
                sort_order = existing["sort_order"]
            else:
                sort_order = conn.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM guides").fetchone()[0]

            content_json = json.dumps(content, ensure_ascii=False)
            with conn:
                if existing is not None:
                    conn.execute(
                        """UPDATE guides
                           SET sort_order = ?, guide_type = ?, plant_id = ?, title = ?,
                               subtitle = ?, timing = ?, badge = ?, content_json = ?
                           WHERE id = ?""",
                        (sort_order, guide_type, plant_id, title, subtitle, timing, badge, content_json, guide_id),
                    )
                else:
                    conn.execute(
                        """INSERT INTO guides (
                            id, sort_order, guide_type, plant_id, title, subtitle, timing, badge, content_json
                           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (guide_id, sort_order, guide_type, plant_id, title, subtitle, timing, badge, content_json),
                    )
            if old_paths:
                new_paths = set(_extract_guide_media_paths(content))
                orphans = [p for p in old_paths if p not in new_paths]
                if orphans:
                    self._cleanup_unreferenced_media(conn, orphans)
            row = conn.execute("SELECT * FROM guides WHERE id = ?", (guide_id,)).fetchone()
            g = dict(row)
            g["content"] = json.loads(g.pop("content_json"))
            return g
        finally:
            conn.close()

    def delete_guide(self, guide_id: str) -> bool:
        conn = self._connect()
        try:
            existing = conn.execute(
                "SELECT content_json FROM guides WHERE id = ?",
                (guide_id,),
            ).fetchone()
            if not existing:
                return False
            media_paths = _extract_guide_media_paths(json.loads(existing["content_json"]))
            with conn:
                cur = conn.execute("DELETE FROM guides WHERE id = ?", (guide_id,))
            if cur.rowcount > 0 and media_paths:
                self._cleanup_unreferenced_media(conn, media_paths)
            return cur.rowcount > 0
        finally:
            conn.close()

    def save_guide_image(
        self,
        *,
        data_bytes: bytes | None = None,
        source_path: str | None = None,
        filename: str = "guide.jpg",
    ) -> dict[str, Any]:
        if data_bytes is not None and source_path is not None:
            raise ValueError("Provide either data_bytes or source_path, not both")

        if source_path is not None:
            resolved_src = _validate_source_path(source_path, self.data_dir)
            if filename == "guide.jpg":
                filename = resolved_src.name
            raw_bytes = resolved_src.read_bytes()
        elif data_bytes is not None:
            raw_bytes = bytes(data_bytes)
        else:
            raise ValueError("Either data_bytes or source_path is required")

        if not raw_bytes:
            raise ValueError("Guide image payload is empty")
        if len(raw_bytes) > MAX_PHOTO_BYTES:
            raise ValueError("Guide image exceeds maximum size of 20 MB")

        img_fmt = detect_image_format(raw_bytes)
        if img_fmt is None:
            raise ValueError("Unsupported or invalid image file (allowed: JPEG, PNG, WebP, HEIC)")

        stem = _validate_filename_stem(filename)
        guides_dir = self.data_dir / "assets" / "guides"
        guides_dir.mkdir(parents=True, exist_ok=True)
        while True:
            rel_path = f"assets/guides/{stem}_{secrets.token_hex(4)}.{img_fmt}"
            abs_path = self.data_dir / rel_path
            if not abs_path.exists():
                break
        abs_path.write_bytes(raw_bytes)
        return {
            "path": rel_path,
            "format": img_fmt,
            "size_bytes": len(raw_bytes),
        }

    def read_media_image(
        self,
        *,
        path: str | None = None,
        plant_id: str | None = None,
        photo_id: int | None = None,
        variant: str = "thumb",
    ) -> dict[str, Any]:
        clean_variant = str(variant or "thumb").strip().lower()
        if clean_variant not in ("thumb", "full"):
            raise ValueError("variant must be 'thumb' or 'full'")

        rel_path: str | None = None
        if path is not None and str(path).strip():
            raw_path = str(path).strip().replace("\\", "/")
            if "\x00" in raw_path or ".." in raw_path.split("/"):
                raise ValueError("Invalid media path: path traversal is not allowed")
            raw_path = raw_path.lstrip("/")
            if not raw_path.startswith(("photos/", "assets/thumbs/", "assets/guides/")):
                raise ValueError("Media path must start with photos/, assets/thumbs/, or assets/guides/")
            rel_path = raw_path
        else:
            pid = str(plant_id or "").strip()
            if not pid:
                raise ValueError("Provide either path or plant_id")
            conn = self._connect()
            try:
                if not conn.execute("SELECT 1 FROM plants WHERE id = ?", (pid,)).fetchone():
                    raise ValueError(f"Plant not found: {pid}")
                if photo_id is not None:
                    row = conn.execute(
                        "SELECT thumb_path, full_path FROM plant_photos WHERE id = ? AND plant_id = ?",
                        (photo_id, pid),
                    ).fetchone()
                    if not row:
                        raise ValueError(f"Photo {photo_id} not found for plant {pid}")
                else:
                    row = conn.execute(
                        """SELECT thumb_path, full_path FROM plant_photos
                           WHERE plant_id = ?
                           ORDER BY is_cover DESC, sort_order ASC, id ASC
                           LIMIT 1""",
                        (pid,),
                    ).fetchone()
                    if not row:
                        raise ValueError(f"No photos found for plant {pid}")
                rel_path = row["full_path"] if clean_variant == "full" else row["thumb_path"]
            finally:
                conn.close()

        data_root = self.data_dir.resolve()
        candidate = (data_root / rel_path).resolve()
        if not candidate.is_relative_to(data_root):
            raise ValueError("Invalid media path: escapes data directory")
        if not candidate.is_file():
            raise ValueError(f"Media file not found: {rel_path}")
        if candidate.stat().st_size > MAX_PHOTO_BYTES:
            raise ValueError("Media file exceeds maximum size of 20 MB")

        raw = candidate.read_bytes()
        img_fmt = detect_image_format(raw)
        if img_fmt is None:
            raise ValueError(f"Unsupported or invalid image file: {rel_path}")
        mime_map = {
            "jpg": "image/jpeg",
            "png": "image/png",
            "webp": "image/webp",
            "heic": "image/heic",
        }
        return {
            "path": rel_path,
            "mime_type": mime_map[img_fmt],
            "size_bytes": len(raw),
            "data_base64": base64.b64encode(raw).decode("ascii"),
        }

    def list_tasks(
        self,
        phase: str | None = None,
        done: bool | None = None,
    ) -> dict[str, Any]:
        conn = self._connect()
        try:
            tasks = [
                dict(r)
                for r in conn.execute(
                    """SELECT * FROM tasks
                       ORDER BY CASE phase WHEN 'now' THEN 0 WHEN 'winter' THEN 1 ELSE 2 END, id ASC"""
                )
            ]
            if phase:
                phase_clean = str(phase).strip()
                if phase_clean != "all":
                    tasks = [t for t in tasks if t["phase"] == phase_clean]
            if done is not None:
                done_int = 1 if done else 0
                tasks = [t for t in tasks if int(t["done"]) == done_int]

            care_log = [
                dict(r)
                for r in conn.execute("SELECT * FROM care_log ORDER BY logged_date DESC, id DESC")
            ]
            zones = [dict(r) for r in conn.execute("SELECT id, title FROM zones ORDER BY sort_order")]
            plants_min = [
                dict(r)
                for r in conn.execute("SELECT id, name, zone_id, zone_label FROM plants ORDER BY sort_order")
            ]
            return {"tasks": tasks, "care_log": care_log, "zones": zones, "plants": plants_min}
        finally:
            conn.close()

    def add_task(self, data: dict[str, Any]) -> dict[str, Any]:
        title = str(data.get("title") or "").strip()
        if not title:
            raise ValueError("Task title is required")
        raw_phase = data.get("phase")
        if raw_phase is None or str(raw_phase).strip() == "":
            phase = "now"
        else:
            if not isinstance(raw_phase, str):
                raise ValueError("phase must be a string")
            phase = raw_phase.strip()
            if phase not in VALID_PHASES:
                raise ValueError(f"Invalid phase: {phase!r} (expected one of {sorted(VALID_PHASES)})")
        zone_id = str(data.get("zone_id") or "general").strip() or "general"
        plant_id = str(data.get("plant_id") or "").strip() or None
        plant_label = str(data.get("plant_label") or "General Garden").strip() or "General Garden"
        ru = str(data.get("ru") or "").strip()
        notes = str(data.get("notes") or "").strip()
        weather_window = str(data.get("weather_window") or "").strip()
        guide_link = normalize_guide_link(data.get("guide_link")) if data.get("guide_link") is not None else None
        guide_label = str(data.get("guide_label")).strip() if data.get("guide_label") is not None else None
        thumb = validate_safe_url(data.get("thumb"), "thumb", allow_relative=True) if data.get("thumb") is not None else None
        if thumb == "":
            thumb = None
        full_photo = (
            validate_safe_url(data.get("full_photo"), "full_photo", allow_relative=True)
            if data.get("full_photo") is not None
            else None
        )
        if full_photo == "":
            full_photo = None
        thumb_cap = str(data.get("thumb_cap")).strip() if data.get("thumb_cap") is not None else None

        conn = self._connect()
        try:
            if plant_id:
                exists = conn.execute("SELECT id, name, zone_id FROM plants WHERE id = ?", (plant_id,)).fetchone()
                if not exists:
                    raise ValueError(f"Unknown plant_id: {plant_id!r}")
                if plant_label == "General Garden":
                    plant_label = exists["name"]
                if zone_id == "general":
                    zone_id = exists["zone_id"]

            with conn:
                cur = conn.execute(
                    """INSERT INTO tasks (
                        phase, title, ru, zone_id, plant_id, plant_label, notes,
                        weather_window, thumb, full_photo, thumb_cap, guide_link, guide_label
                       ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        phase,
                        title,
                        ru,
                        zone_id,
                        plant_id,
                        plant_label,
                        notes,
                        weather_window,
                        thumb,
                        full_photo,
                        thumb_cap,
                        guide_link,
                        guide_label,
                    ),
                )
                row = conn.execute("SELECT * FROM tasks WHERE id = ?", (cur.lastrowid,)).fetchone()
            return dict(row)
        finally:
            conn.close()

    def update_task(self, task_id: int, data: dict[str, Any]) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            existing = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if not existing:
                return None

            updates: dict[str, Any] = {}
            if "done" in data:
                done_val = 1 if data["done"] else 0
                updates["done"] = done_val
                updates["completed_at"] = utc_now_iso() if done_val else None
            for field in ("title", "ru", "zone_id", "plant_label", "notes", "weather_window", "guide_label"):
                if field in data:
                    val = str(data[field] or "").strip()
                    if field == "title" and not val:
                        raise ValueError("Task title cannot be empty")
                    updates[field] = val
            if "guide_link" in data:
                updates["guide_link"] = normalize_guide_link(data["guide_link"])
            if "phase" in data:
                phase_val = data["phase"]
                if not isinstance(phase_val, str):
                    raise ValueError("phase must be a string")
                phase_clean = phase_val.strip()
                if phase_clean not in VALID_PHASES:
                    raise ValueError(f"Invalid phase: {phase_clean!r} (expected one of {sorted(VALID_PHASES)})")
                updates["phase"] = phase_clean
            if "plant_id" in data:
                pid = str(data["plant_id"] or "").strip() or None
                if pid and not conn.execute("SELECT 1 FROM plants WHERE id = ?", (pid,)).fetchone():
                    raise ValueError(f"Unknown plant_id: {pid!r}")
                updates["plant_id"] = pid
            for opt_field in ("thumb", "full_photo"):
                if opt_field in data:
                    raw_opt = data[opt_field]
                    val = validate_safe_url(raw_opt, opt_field, allow_relative=True) if raw_opt is not None else None
                    updates[opt_field] = val or None
            if "thumb_cap" in data:
                val = str(data["thumb_cap"] or "").strip() if data["thumb_cap"] is not None else ""
                updates["thumb_cap"] = val or None

            if updates:
                cols = ", ".join(f"{k} = ?" for k in updates)
                vals = list(updates.values()) + [task_id]
                with conn:
                    conn.execute(f"UPDATE tasks SET {cols} WHERE id = ?", vals)
                    if updates.get("done") == 1 and data.get("log_care"):
                        conn.execute(
                            """INSERT INTO care_log (
                                logged_date, plant_label, plant_id, action, product_dose, notes, task_id
                               ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                            (
                                today_iso(),
                                updates.get("plant_label", existing["plant_label"]),
                                updates.get("plant_id", existing["plant_id"]),
                                updates.get("title", existing["title"]),
                                str(data.get("product_dose") or "").strip(),
                                str(data.get("care_notes") or "").strip(),
                                task_id,
                            ),
                        )

            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            return dict(row)
        finally:
            conn.close()

    def delete_task(self, task_id: int) -> bool:
        conn = self._connect()
        try:
            with conn:
                cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            return cur.rowcount > 0
        finally:
            conn.close()

    def list_care_log(
        self,
        plant_id: str | None = None,
        since: str | None = None,
        until: str | None = None,
        limit: int = 100,
    ) -> dict[str, Any]:
        clean_since = _validate_iso_date(since, "since") if since and str(since).strip() else None
        clean_until = _validate_iso_date(until, "until") if until and str(until).strip() else None
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise ValueError("limit must be an integer")
        bounded_limit = max(1, min(limit, 500))

        clauses: list[str] = []
        params: list[Any] = []
        if plant_id and str(plant_id).strip():
            clauses.append("plant_id = ?")
            params.append(str(plant_id).strip())
        if clean_since:
            clauses.append("logged_date >= ?")
            params.append(clean_since)
        if clean_until:
            clauses.append("logged_date <= ?")
            params.append(clean_until)

        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        conn = self._connect()
        try:
            rows = conn.execute(
                f"SELECT * FROM care_log {where} ORDER BY logged_date DESC, id DESC LIMIT ?",
                params + [bounded_limit],
            ).fetchall()
            entries = [dict(r) for r in rows]
            return {"care_log": entries, "total": len(entries)}
        finally:
            conn.close()

    def add_care_log(self, data: dict[str, Any]) -> dict[str, Any]:
        action = str(data.get("action") or "").strip()
        if not action:
            raise ValueError("Action description is required")
        logged_date = _validate_iso_date(data.get("logged_date"), "logged_date")
        plant_label = str(data.get("plant_label") or "").strip() or "General Garden"
        product_dose = str(data.get("product_dose") or "").strip()
        notes = str(data.get("notes") or "").strip()
        plant_id = str(data.get("plant_id") or "").strip() or None
        raw_task_id = data.get("task_id")
        task_id: int | None
        if raw_task_id is None or (isinstance(raw_task_id, str) and not raw_task_id.strip()):
            task_id = None
        elif isinstance(raw_task_id, bool) or isinstance(raw_task_id, float):
            raise ValueError("task_id must be an integer")
        else:
            try:
                task_id = int(raw_task_id)
            except (TypeError, ValueError) as exc:
                raise ValueError("task_id must be an integer") from exc

        conn = self._connect()
        try:
            if plant_id:
                prow = conn.execute("SELECT id, name FROM plants WHERE id = ?", (plant_id,)).fetchone()
                if not prow:
                    raise ValueError(f"Unknown plant_id: {plant_id!r}")
                if plant_label == "General Garden":
                    plant_label = prow["name"]
            if task_id is not None:
                if not conn.execute("SELECT 1 FROM tasks WHERE id = ?", (task_id,)).fetchone():
                    raise ValueError(f"Unknown task_id: {task_id!r}")

            with conn:
                cur = conn.execute(
                    """INSERT INTO care_log (
                        logged_date, plant_label, plant_id, action, product_dose, notes, task_id
                       ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (logged_date, plant_label, plant_id, action, product_dose, notes, task_id),
                )
                row = conn.execute("SELECT * FROM care_log WHERE id = ?", (cur.lastrowid,)).fetchone()
            return dict(row)
        finally:
            conn.close()

    def update_care_log(self, entry_id: int, data: dict[str, Any]) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            existing = conn.execute("SELECT * FROM care_log WHERE id = ?", (entry_id,)).fetchone()
            if not existing:
                return None

            updates: dict[str, Any] = {}
            if "action" in data:
                action_val = str(data["action"] or "").strip()
                if not action_val:
                    raise ValueError("Action description cannot be empty")
                updates["action"] = action_val
            if "logged_date" in data:
                raw_date = str(data["logged_date"] or "").strip()
                if not raw_date:
                    raise ValueError("logged_date cannot be empty")
                updates["logged_date"] = _validate_iso_date(raw_date, "logged_date")
            for field in ("plant_label", "product_dose", "notes"):
                if field in data:
                    val = str(data[field] or "").strip()
                    if field == "plant_label" and not val:
                        val = "General Garden"
                    updates[field] = val
            if "plant_id" in data:
                pid = str(data["plant_id"] or "").strip() or None
                if pid:
                    prow = conn.execute("SELECT id, name FROM plants WHERE id = ?", (pid,)).fetchone()
                    if not prow:
                        raise ValueError(f"Unknown plant_id: {pid!r}")
                    if "plant_label" not in updates and existing["plant_label"] == "General Garden":
                        updates["plant_label"] = prow["name"]
                updates["plant_id"] = pid
            if "task_id" in data:
                raw_tid = data["task_id"]
                if raw_tid is None or (isinstance(raw_tid, str) and not raw_tid.strip()):
                    updates["task_id"] = None
                else:
                    if isinstance(raw_tid, bool) or isinstance(raw_tid, float):
                        raise ValueError("task_id must be an integer")
                    if not isinstance(raw_tid, int):
                        try:
                            tid = int(raw_tid)
                        except (TypeError, ValueError) as exc:
                            raise ValueError("task_id must be an integer") from exc
                    else:
                        tid = raw_tid
                    if not conn.execute("SELECT 1 FROM tasks WHERE id = ?", (tid,)).fetchone():
                        raise ValueError(f"Unknown task_id: {tid!r}")
                    updates["task_id"] = tid

            if updates:
                cols = ", ".join(f"{k} = ?" for k in updates)
                vals = list(updates.values()) + [entry_id]
                with conn:
                    conn.execute(f"UPDATE care_log SET {cols} WHERE id = ?", vals)
            row = conn.execute("SELECT * FROM care_log WHERE id = ?", (entry_id,)).fetchone()
            return dict(row)
        finally:
            conn.close()

    def delete_care_log(self, entry_id: int) -> bool:
        conn = self._connect()
        try:
            with conn:
                cur = conn.execute("DELETE FROM care_log WHERE id = ?", (entry_id,))
            return cur.rowcount > 0
        finally:
            conn.close()

    def list_shopping(
        self,
        category: str | None = None,
        bought: bool | None = None,
    ) -> dict[str, Any]:
        conn = self._connect()
        try:
            items = [
                dict(r)
                for r in conn.execute(
                    """SELECT * FROM shopping_items
                       ORDER BY CASE when_needed WHEN 'now' THEN 0 WHEN 'winter' THEN 1 ELSE 2 END, id ASC"""
                )
            ]
            if category:
                cat_clean = str(category).strip()
                if cat_clean != "all":
                    items = [i for i in items if i["category"] == cat_clean]
            if bought is not None:
                bought_int = 1 if bought else 0
                items = [i for i in items if int(i["bought"]) == bought_int]

            plants_min = [
                dict(r)
                for r in conn.execute("SELECT id, name, zone_label FROM plants ORDER BY sort_order")
            ]
            return {"items": items, "plants": plants_min}
        finally:
            conn.close()

    def add_shopping_item(self, data: dict[str, Any]) -> dict[str, Any]:
        name = str(data.get("name") or "").strip()
        if not name:
            raise ValueError("Item name is required")
        raw_cat = data.get("category")
        if raw_cat is None or str(raw_cat).strip() == "":
            category = "other"
        else:
            if not isinstance(raw_cat, str):
                raise ValueError("category must be a string")
            category = raw_cat.strip()
            if category not in VALID_SHOP_CATS:
                raise ValueError(f"Invalid category: {category!r} (expected one of {sorted(VALID_SHOP_CATS)})")
        raw_when = data.get("when_needed")
        if raw_when is None or str(raw_when).strip() == "":
            when_needed = "winter"
        else:
            if not isinstance(raw_when, str):
                raise ValueError("when_needed must be a string")
            when_needed = raw_when.strip()
            if when_needed not in VALID_PHASES:
                raise ValueError(f"Invalid when_needed: {when_needed!r} (expected one of {sorted(VALID_PHASES)})")
        ru = str(data.get("ru") or "").strip()
        qty = str(data.get("qty") or "").strip()
        for_plant = str(data.get("for_plant") or "").strip()
        plant_id = str(data.get("plant_id") or "").strip() or None
        notes = str(data.get("notes") or "").strip()

        conn = self._connect()
        try:
            if plant_id:
                prow = conn.execute("SELECT id, name FROM plants WHERE id = ?", (plant_id,)).fetchone()
                if not prow:
                    raise ValueError(f"Unknown plant_id: {plant_id!r}")
                if not for_plant:
                    for_plant = prow["name"]

            with conn:
                cur = conn.execute(
                    """INSERT INTO shopping_items (
                        category, name, ru, qty, when_needed, for_plant, plant_id, notes
                       ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (category, name, ru, qty, when_needed, for_plant, plant_id, notes),
                )
                row = conn.execute("SELECT * FROM shopping_items WHERE id = ?", (cur.lastrowid,)).fetchone()
            return dict(row)
        finally:
            conn.close()

    def update_shopping_item(self, item_id: int, data: dict[str, Any]) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            existing = conn.execute("SELECT * FROM shopping_items WHERE id = ?", (item_id,)).fetchone()
            if not existing:
                return None

            updates: dict[str, Any] = {}
            if "bought" in data:
                bought_val = 1 if data["bought"] else 0
                updates["bought"] = bought_val
                updates["bought_at"] = utc_now_iso() if bought_val else None
            for field in ("name", "ru", "qty", "for_plant", "notes"):
                if field in data:
                    val = str(data[field] or "").strip()
                    if field == "name" and not val:
                        raise ValueError("Item name cannot be empty")
                    updates[field] = val
            if "category" in data:
                cat_val = data["category"]
                if not isinstance(cat_val, str):
                    raise ValueError("category must be a string")
                cat_clean = cat_val.strip()
                if cat_clean not in VALID_SHOP_CATS:
                    raise ValueError(f"Invalid category: {cat_clean!r} (expected one of {sorted(VALID_SHOP_CATS)})")
                updates["category"] = cat_clean
            if "when_needed" in data:
                when_val = data["when_needed"]
                if not isinstance(when_val, str):
                    raise ValueError("when_needed must be a string")
                when_clean = when_val.strip()
                if when_clean not in VALID_PHASES:
                    raise ValueError(f"Invalid when_needed: {when_clean!r} (expected one of {sorted(VALID_PHASES)})")
                updates["when_needed"] = when_clean
            if "plant_id" in data:
                pid = str(data["plant_id"] or "").strip() or None
                if pid and not conn.execute("SELECT 1 FROM plants WHERE id = ?", (pid,)).fetchone():
                    raise ValueError(f"Unknown plant_id: {pid!r}")
                updates["plant_id"] = pid

            if updates:
                cols = ", ".join(f"{k} = ?" for k in updates)
                vals = list(updates.values()) + [item_id]
                with conn:
                    conn.execute(f"UPDATE shopping_items SET {cols} WHERE id = ?", vals)
            row = conn.execute("SELECT * FROM shopping_items WHERE id = ?", (item_id,)).fetchone()
            return dict(row)
        finally:
            conn.close()

    def delete_shopping_item(self, item_id: int) -> bool:
        conn = self._connect()
        try:
            with conn:
                cur = conn.execute("DELETE FROM shopping_items WHERE id = ?", (item_id,))
            return cur.rowcount > 0
        finally:
            conn.close()
