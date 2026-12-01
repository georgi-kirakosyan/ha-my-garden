# Changelog

## 0.1.3

- Removed technical storage, database, server, and API jargon from the web UI:
  - Replaced `Save to SQLite`, `Loading from SQLite...`, `garden.db` toasts/confirmations, CLI/container error banners, and MCP/REST API helper text with plain user-facing copy.
  - Simplified `URL` and `Full-res` labels/links to `Link`, `Original photo`, and `Full size`, cleaned up the footer bar, and removed the static rail database status indicator.

## 0.1.2

- Redesigned the web UI in a native Frigate-in-Home-Assistant layout with a Garden Green accent (`#22c55e` dark / `#16a34a` light):
  - Slim 56px left icon rail on desktop with hover tooltips, count badges, and live SQLite indicator, automatically switching to a fixed bottom navigation bar on mobile.
  - Compact sticky contextual topbars replacing hero and page header banners, plus circular-icon HA Tile cards on Overview.
  - Full Dark / Light / Auto theme switcher (`localStorage` + `prefers-color-scheme`) with zero-flash initial load script across all pages.

## 0.1.1

- Added `get_photo_image` MCP tool returning uploaded plant photos and guide images as multimodal `image` blocks for visual inspection by AI assistants.
- Added `update_care_log` MCP tool and `PATCH /api/care-log/<id>` endpoint.
- Exposed `sort_order` on `add_plant` / `update_plant` and `thumb`, `full_photo`, `thumb_cap` on `add_task` / `update_task`.
- Safely render inline `<strong>`, `<em>`, `<code>`, and `<br>` tags inside Care & Pruning Guide steps.

## 0.1.0

- Initial Home Assistant App release (`amd64` & `aarch64`) with Ingress UI, `/api/health` watchdog, and persistent `/config` (`addon_config:rw`) SQLite + media storage.
- Full-coverage MCP server (`POST /mcp` with optional Bearer token auth, plus `mcp_server.py` stdio transport) covering profile, zones, plants, dated seasonal photo galleries, reference URLs, care/pruning guides & guide images, seasonal tasks, shopping list, and care history log.
- Generic starter database initialization (4 starter zones, clean profile, no personal seed data) while remaining 100% schema-compatible with existing `garden.db` files.
- Support for Pillow + HEIC (`pillow-heif`) thumbnailing inside Linux containers.
