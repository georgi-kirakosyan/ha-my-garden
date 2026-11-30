# Changelog

## 0.1.0

- Initial Home Assistant App release (`amd64` & `aarch64`) with Ingress UI, `/api/health` watchdog, and persistent `/config` (`addon_config:rw`) SQLite + media storage.
- Full-coverage MCP server (`POST /mcp` with optional Bearer token auth, plus `mcp_server.py` stdio transport) covering profile, zones, plants, dated seasonal photo galleries, reference URLs, care/pruning guides & guide images, seasonal tasks, shopping list, and care history log.
- Generic starter database initialization (4 starter zones, clean profile, no personal seed data) while remaining 100% schema-compatible with existing `garden.db` files.
- Support for Pillow + HEIC (`pillow-heif`) thumbnailing inside Linux containers.
