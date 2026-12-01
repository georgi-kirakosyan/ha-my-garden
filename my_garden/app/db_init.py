#!/usr/bin/env python3
"""Initialize and migrate the SQLite database (garden.db) for My Garden."""

from __future__ import annotations

import os
import re
import sqlite3
from pathlib import Path

from typing import Any

REPO_DIR = Path(__file__).resolve().parent
DB_PATH = REPO_DIR / "garden.db"

_DATE_DIR_RE = re.compile(r"(?:^|/)photos/(\d{4}-\d{2}-\d{2})/")
_URL_SCHEME_RE = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*):")


def resolve_paths(
    data_dir: Path | str | None = None,
    db_path: Path | str | None = None,
) -> tuple[Path, Path]:
    """Resolve (data_dir, db_path) from explicit args, env vars, or app defaults."""
    if data_dir is not None:
        resolved_data = Path(data_dir).expanduser().resolve()
    else:
        env_data = os.environ.get("GARDEN_DATA_DIR", "").strip()
        resolved_data = Path(env_data).expanduser().resolve() if env_data else REPO_DIR

    if db_path is not None:
        resolved_db = Path(db_path).expanduser().resolve()
    elif data_dir is not None:
        resolved_db = resolved_data / "garden.db"
    else:
        env_db = os.environ.get("GARDEN_DB_PATH", "").strip()
        resolved_db = Path(env_db).expanduser().resolve() if env_db else (resolved_data / "garden.db")

    return resolved_data, resolved_db


def _extract_date_from_path(path_str: str | None) -> str:
    if not path_str:
        return ""
    match = _DATE_DIR_RE.search(path_str.replace("\\", "/"))
    return match.group(1) if match else ""


def validate_safe_url(value: Any, field_name: str, *, allow_relative: bool = True) -> str | None:
    """Validate that a URL or relative path uses only http(s) or relative paths without control chars."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string")
    s = value.strip()
    if not s:
        return ""
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in s):
        raise ValueError(f"Invalid {field_name}: control characters are not allowed")
    if s.startswith("//"):
        raise ValueError(f"Invalid {field_name}: protocol-relative URLs are not allowed")
    scheme_match = _URL_SCHEME_RE.match(s)
    if scheme_match:
        if scheme_match.group(1).lower() not in ("http", "https"):
            raise ValueError(f"Invalid {field_name}: unsupported URL scheme")
    elif not allow_relative:
        raise ValueError(f"{field_name} must start with http:// or https://")
    return s


def normalize_guide_link(link: str | None) -> str | None:
    """Convert root-anchored /guides links into Ingress-safe relative guides.html links."""
    s = validate_safe_url(link, "guide_link", allow_relative=True)
    if s is None or not s:
        return s
    if s.startswith("/guides.html"):
        return s[1:]
    if s in ("/guides", "/guides/"):
        return "guides.html"
    if s.startswith(("/guides?", "/guides#")):
        return "guides.html" + s[len("/guides"):]
    if s.startswith(("/guides/?", "/guides/#")):
        return "guides.html" + s[len("/guides/"):]
    return s


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS garden_profile (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS zones (
    id TEXT PRIMARY KEY,
    sort_order INTEGER NOT NULL,
    num TEXT NOT NULL,
    title TEXT NOT NULL,
    ru TEXT NOT NULL,
    description TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS plants (
    id TEXT PRIMARY KEY,
    sort_order INTEGER NOT NULL,
    zone_id TEXT NOT NULL REFERENCES zones(id),
    zone_label TEXT NOT NULL,
    order_label TEXT NOT NULL,
    name TEXT NOT NULL,
    ru TEXT NOT NULL,
    sci TEXT NOT NULL,
    status TEXT NOT NULL,
    photo_label TEXT NOT NULL,
    local_thumb TEXT,
    local_full TEXT,
    notes TEXT NOT NULL,
    wiki TEXT DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS plant_refs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plant_id TEXT NOT NULL REFERENCES plants(id) ON DELETE CASCADE,
    sort_order INTEGER NOT NULL,
    url TEXT NOT NULL,
    attribution TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS plant_photos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plant_id TEXT NOT NULL REFERENCES plants(id) ON DELETE CASCADE,
    sort_order INTEGER NOT NULL DEFAULT 1,
    thumb_path TEXT NOT NULL,
    full_path TEXT NOT NULL,
    taken_date TEXT NOT NULL DEFAULT '',
    caption TEXT NOT NULL DEFAULT '',
    is_cover INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_plant_photos_plant
    ON plant_photos(plant_id, sort_order, id);

CREATE TABLE IF NOT EXISTS guides (
    id TEXT PRIMARY KEY,
    sort_order INTEGER NOT NULL,
    guide_type TEXT NOT NULL,
    plant_id TEXT REFERENCES plants(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    subtitle TEXT DEFAULT '',
    timing TEXT DEFAULT '',
    badge TEXT DEFAULT '',
    content_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT UNIQUE,
    phase TEXT NOT NULL CHECK(phase IN ('now', 'winter', 'spring')),
    title TEXT NOT NULL,
    ru TEXT NOT NULL DEFAULT '',
    zone_id TEXT NOT NULL DEFAULT 'general',
    plant_id TEXT REFERENCES plants(id) ON DELETE SET NULL,
    plant_label TEXT NOT NULL DEFAULT 'General Garden',
    notes TEXT NOT NULL DEFAULT '',
    weather_window TEXT NOT NULL DEFAULT '',
    thumb TEXT,
    full_photo TEXT,
    thumb_cap TEXT,
    guide_link TEXT,
    guide_label TEXT,
    done INTEGER NOT NULL DEFAULT 0,
    completed_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS shopping_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT UNIQUE,
    category TEXT NOT NULL CHECK(category IN ('treatments', 'tools', 'soil', 'other')),
    name TEXT NOT NULL,
    ru TEXT NOT NULL DEFAULT '',
    qty TEXT NOT NULL DEFAULT '',
    when_needed TEXT NOT NULL CHECK(when_needed IN ('now', 'winter', 'spring')) DEFAULT 'winter',
    for_plant TEXT NOT NULL DEFAULT '',
    plant_id TEXT REFERENCES plants(id) ON DELETE SET NULL,
    notes TEXT NOT NULL DEFAULT '',
    bought INTEGER NOT NULL DEFAULT 0,
    bought_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS care_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    logged_date TEXT NOT NULL,
    plant_label TEXT NOT NULL,
    plant_id TEXT REFERENCES plants(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    product_dose TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    task_id INTEGER REFERENCES tasks(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


def default_profile() -> dict[str, str]:
    """Return baseline garden profile keys without personal location defaults."""
    garden_name = os.environ.get("GARDEN_NAME", "").strip() or "My Garden"
    return {
        "garden_name": garden_name,
        "location": "",
        "climate": "",
        "frost_window": "",
        "soil_notes": "",
        "safety_notes": "",
    }


DEFAULT_ZONES: list[tuple[str, int, str, str, str, str]] = [
    ("main", 1, "01", "Main Garden", "", "Primary outdoor garden area, lawn, and borders."),
    ("beds", 2, "02", "Garden Beds & Planters", "", "Raised beds, vegetable plots, berries, and ornamental planters."),
    ("trees", 3, "03", "Trees & Shrubs", "", "Fruit trees, shade trees, vines, and woody perennials."),
    ("patio", 4, "04", "Patio & Containers", "", "Potted plants, herbs, and terrace or indoor containers."),
]


def init_db(
    db_path: Path | str | None = None,
    data_dir: Path | str | None = None,
) -> Path:
    """Create tables if missing, seed generic starter defaults on fresh DB, and run idempotent migrations."""
    _, resolved_db = resolve_paths(data_dir=data_dir, db_path=db_path)
    resolved_db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(resolved_db, timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(SCHEMA_SQL)

        with conn:
            for k, v in default_profile().items():
                conn.execute(
                    "INSERT OR IGNORE INTO garden_profile (key, value) VALUES (?, ?)",
                    (k, v),
                )

            existing_zones = conn.execute("SELECT COUNT(*) FROM zones").fetchone()[0]
            existing_plants = conn.execute("SELECT COUNT(*) FROM plants").fetchone()[0]
            if existing_zones == 0 and existing_plants == 0:
                for z in DEFAULT_ZONES:
                    conn.execute(
                        """INSERT OR IGNORE INTO zones (id, sort_order, num, title, ru, description)
                           VALUES (?, ?, ?, ?, ?, ?)""",
                        z,
                    )

            # Idempotent migration: populate plant_photos for legacy plants with cover paths but no photo rows yet
            plants_to_migrate = conn.execute(
                """SELECT p.id, p.photo_label, p.local_thumb, p.local_full
                   FROM plants p
                   WHERE p.local_thumb IS NOT NULL
                     AND p.local_full IS NOT NULL
                     AND NOT EXISTS (SELECT 1 FROM plant_photos pp WHERE pp.plant_id = p.id)
                   ORDER BY p.sort_order"""
            ).fetchall()
            for row in plants_to_migrate:
                taken_date = _extract_date_from_path(row["local_full"])
                conn.execute(
                    """INSERT INTO plant_photos (
                        plant_id, sort_order, thumb_path, full_path, taken_date, caption, is_cover
                       ) VALUES (?, 1, ?, ?, ?, ?, 1)""",
                    (
                        row["id"],
                        row["local_thumb"],
                        row["local_full"],
                        taken_date,
                        row["photo_label"] or "",
                    ),
                )

            # Idempotent normalization of legacy /guides links to Ingress-safe relative guides.html
            conn.execute(
                """UPDATE tasks
                   SET guide_link = 'guides.html' || substr(guide_link, 8)
                   WHERE guide_link = '/guides'
                      OR guide_link LIKE '/guides?%'
                      OR guide_link LIKE '/guides#%'"""
            )
            conn.execute(
                """UPDATE tasks
                   SET guide_link = 'guides.html' || substr(guide_link, 9)
                   WHERE guide_link = '/guides/'
                      OR guide_link LIKE '/guides/?%'
                      OR guide_link LIKE '/guides/#%'"""
            )
            conn.execute(
                """UPDATE tasks
                   SET guide_link = substr(guide_link, 2)
                   WHERE guide_link LIKE '/guides.html%'"""
            )
    finally:
        conn.close()
    return resolved_db


if __name__ == "__main__":
    resolved_data_dir, resolved_db_path = resolve_paths()
    final_db = init_db(db_path=resolved_db_path, data_dir=resolved_data_dir)
    conn = sqlite3.connect(final_db)
    try:
        counts = {
            tbl: conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            for tbl in (
                "garden_profile",
                "zones",
                "plants",
                "plant_refs",
                "plant_photos",
                "guides",
                "tasks",
                "shopping_items",
                "care_log",
            )
        }
    finally:
        conn.close()
    print("Initialized", final_db)
    for k, v in counts.items():
        print(f"  {k}: {v}")
