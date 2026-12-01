"""Zero-dependency JSON-RPC 2.0 MCP server layer for My Garden.

Shared by the stdio transport (`mcp_server.py`) and HTTP `POST /mcp` (`server.py`).
Exposes full CRUD across profile, zones, plants, dated seasonal photos,
reference links, guides & guide images, seasonal tasks, shopping items, and care log.
"""

from __future__ import annotations

import datetime
import json
from typing import Any, Callable

from garden_store import (
    VALID_GUIDE_TYPES,
    VALID_PHASES,
    VALID_SHOP_CATS,
    VALID_STATUSES,
    GardenStore,
    decode_base64_image,
)

LATEST_PROTOCOL_VERSION = "2025-03-26"
SUPPORTED_PROTOCOL_VERSIONS = ("2025-03-26", "2024-11-05")

SERVER_INFO = {
    "name": "my-garden-mcp",
    "version": "0.1.4",
}

SERVER_INSTRUCTIONS = (
    "My Garden SQLite database (garden.db). "
    "Manage garden profile (location, climate, frost window, soil, safety rules), "
    "garden zones, plants (English, optional alternate/local name, Latin scientific name), "
    "dated seasonal photos (append new photos rather than overwriting older ones), "
    "reference URLs, care/pruning guides and guide images, seasonal tasks, shopping supplies, "
    "and year-over-year care history. Check garden://profile before recommending treatments."
)

_PLANT_STATUS_LIST = sorted(VALID_STATUSES)
_PHASE_LIST = sorted(VALID_PHASES)
_SHOP_CAT_LIST = sorted(VALID_SHOP_CATS)
_GUIDE_TYPE_LIST = sorted(VALID_GUIDE_TYPES)


def _tool_def(
    name: str,
    description: str,
    properties: dict[str, Any],
    required: list[str] | None = None,
) -> dict[str, Any]:
    schema: dict[str, Any] = {
        "type": "object",
        "properties": properties,
    }
    if required:
        schema["required"] = required
    return {
        "name": name,
        "description": description,
        "inputSchema": schema,
    }


TOOL_DEFINITIONS: list[dict[str, Any]] = [
    # --- Overview & Profile (3) ---
    _tool_def(
        "get_garden_summary",
        "Get garden overview counts, profile settings, zone summaries, urgent tasks, and grab-now shopping items.",
        {},
    ),
    _tool_def(
        "get_garden_profile",
        "Read the garden profile (garden_name, location, climate, frost_window, soil_notes, safety_notes, and custom keys).",
        {},
    ),
    _tool_def(
        "update_garden_profile",
        "Create or update garden profile settings such as garden_name, location, climate, frost_window, soil_notes, or safety_notes.",
        {
            "updates": {
                "type": "object",
                "description": "Key-value map of profile fields to set (pass null to clear a field or delete a custom key).",
                "additionalProperties": {"type": ["string", "null"]},
            },
        },
        required=["updates"],
    ),
    # --- Zones (4) ---
    _tool_def(
        "list_zones",
        "List all garden zones ordered by sort_order, including plant counts.",
        {},
    ),
    _tool_def(
        "add_zone",
        "Create a new garden zone (e.g. 'vegetable-beds', 'greenhouse', 'orchard').",
        {
            "title": {"type": "string", "description": "Display title for the zone."},
            "id": {"type": "string", "description": "Optional custom slug ID (auto-disambiguated if taken)."},
            "ru": {"type": "string", "description": "Optional alternate/local language title."},
            "num": {"type": "string", "description": "Display badge number (e.g. '05')."},
            "description": {"type": "string", "description": "Zone description (exposure, soil, contents)."},
            "sort_order": {"type": "integer", "description": "Optional display sort order integer."},
        },
        required=["title"],
    ),
    _tool_def(
        "update_zone",
        "Update title, alternate label, badge number, description, or sort_order on an existing garden zone.",
        {
            "zone_id": {"type": "string", "description": "Existing zone ID."},
            "title": {"type": "string"},
            "ru": {"type": "string"},
            "num": {"type": "string"},
            "description": {"type": "string"},
            "sort_order": {"type": "integer"},
        },
        required=["zone_id"],
    ),
    _tool_def(
        "delete_zone",
        "Delete an empty garden zone (fails if any plants are still assigned to it).",
        {
            "zone_id": {"type": "string", "description": "Zone ID to delete."},
        },
        required=["zone_id"],
    ),
    # --- Plants & References (7) ---
    _tool_def(
        "list_plants",
        "List garden zones and plants (with photos and reference links), optionally filtered by zone_id or search query.",
        {
            "zone_id": {
                "type": "string",
                "description": "Filter by zone ID (e.g. 'main', 'beds', 'trees', 'patio', or 'all').",
            },
            "query": {
                "type": "string",
                "description": "Case-insensitive search across plant names, scientific name, zone, status, and notes.",
            },
        },
    ),
    _tool_def(
        "get_plant",
        "Fetch full details, dated photo gallery, and reference links for a single plant by ID.",
        {
            "plant_id": {
                "type": "string",
                "description": "Plant ID / slug (e.g. 'apple-tree', 'tomato', 'blueberry').",
            },
        },
        required=["plant_id"],
    ),
    _tool_def(
        "add_plant",
        "Add a new plant to garden.db with names, zone, optional initial cover photo, and reference URLs.",
        {
            "name": {"type": "string", "description": "Primary English plant name."},
            "zone_id": {
                "type": "string",
                "description": "Existing zone ID (see list_zones).",
            },
            "id": {"type": "string", "description": "Optional custom slug ID (auto-disambiguated if taken)."},
            "ru": {"type": "string", "description": "Optional local/alternate language plant name."},
            "sci": {"type": "string", "description": "Latin scientific name."},
            "order_label": {"type": "string", "description": "Position/order label (e.g. 'Tree 1', 'Row 2')."},
            "zone_label": {"type": "string", "description": "Optional custom zone display label."},
            "status": {
                "type": "string",
                "enum": _PLANT_STATUS_LIST,
                "description": "Identification confidence status.",
            },
            "photo_label": {"type": "string", "description": "Short label for the primary photo."},
            "sort_order": {"type": "integer", "description": "Optional display sort order integer."},
            "notes": {"type": "string", "description": "Identification and care notes."},
            "wiki": {"type": "string", "description": "Wikipedia or reference article URL."},
            "ref_url": {"type": "string", "description": "Optional reference photo URL (http/https)."},
            "ref_attr": {"type": "string", "description": "Attribution text for ref_url."},
            "photo": {
                "type": "object",
                "description": "Optional initial cover photo (source_path or content_base64, filename, taken_date, caption).",
                "properties": {
                    "source_path": {"type": "string"},
                    "content_base64": {"type": "string"},
                    "filename": {"type": "string"},
                    "taken_date": {"type": "string"},
                    "caption": {"type": "string"},
                },
            },
        },
        required=["name", "zone_id"],
    ),
    _tool_def(
        "update_plant",
        "Update metadata, identification status, zone, sort_order, or notes on an existing plant.",
        {
            "plant_id": {"type": "string", "description": "Existing plant ID."},
            "name": {"type": "string"},
            "ru": {"type": "string"},
            "sci": {"type": "string"},
            "zone_id": {"type": "string"},
            "zone_label": {"type": "string"},
            "order_label": {"type": "string"},
            "sort_order": {"type": "integer"},
            "status": {"type": "string", "enum": _PLANT_STATUS_LIST},
            "photo_label": {"type": "string"},
            "notes": {"type": "string"},
            "wiki": {"type": "string"},
        },
        required=["plant_id"],
    ),
    _tool_def(
        "delete_plant",
        "Delete a plant and its photo gallery / reference links (unreferenced uploaded media files are cleaned up).",
        {
            "plant_id": {"type": "string", "description": "Plant ID to delete."},
        },
        required=["plant_id"],
    ),
    _tool_def(
        "add_plant_reference",
        "Add a web reference photo URL (with attribution) to an existing plant.",
        {
            "plant_id": {"type": "string", "description": "Plant ID."},
            "url": {"type": "string", "description": "Reference photo URL starting with http:// or https://."},
            "attribution": {"type": "string", "description": "Photographer / license attribution."},
        },
        required=["plant_id", "url"],
    ),
    _tool_def(
        "delete_plant_reference",
        "Remove a web reference photo URL from a plant by reference ID.",
        {
            "plant_id": {"type": "string", "description": "Plant ID."},
            "ref_id": {"type": "integer", "description": "Reference ID from plant.refs."},
        },
        required=["plant_id", "ref_id"],
    ),
    # --- Plant Photos (5) ---
    _tool_def(
        "add_plant_photo",
        "Attach a dated photo to an existing plant from a local file path or base64 payload, auto-generating an 820px thumbnail.",
        {
            "plant_id": {"type": "string", "description": "Plant ID to attach the photo to."},
            "source_path": {
                "type": "string",
                "description": "Path to a local image file (JPEG, PNG, WebP, or HEIC).",
            },
            "content_base64": {
                "type": "string",
                "description": "Base64-encoded image bytes (or data:image/...;base64,... URL).",
            },
            "filename": {"type": "string", "description": "Optional filename hint."},
            "taken_date": {"type": "string", "description": "Shoot date in YYYY-MM-DD format (defaults to today)."},
            "caption": {"type": "string", "description": "Photo caption (angle, buds, pests, bloom stage)."},
            "set_cover": {
                "type": "boolean",
                "description": "Set this photo as the plant's cover thumbnail (first photo is always cover).",
            },
        },
        required=["plant_id"],
    ),
    _tool_def(
        "update_plant_photo",
        "Update caption, shoot date, sort_order, or cover status on an existing gallery photo.",
        {
            "plant_id": {"type": "string", "description": "Plant ID."},
            "photo_id": {"type": "integer", "description": "Photo ID from plant.photos."},
            "caption": {"type": "string"},
            "taken_date": {"type": "string", "description": "Shoot date in YYYY-MM-DD format (or empty string to clear)."},
            "sort_order": {"type": "integer"},
            "set_cover": {"type": "boolean"},
        },
        required=["plant_id", "photo_id"],
    ),
    _tool_def(
        "set_plant_cover_photo",
        "Promote one of a plant's existing gallery photos to be its cover thumbnail.",
        {
            "plant_id": {"type": "string", "description": "Plant ID."},
            "photo_id": {"type": "integer", "description": "Photo ID from plant.photos."},
        },
        required=["plant_id", "photo_id"],
    ),
    _tool_def(
        "delete_plant_photo",
        "Delete a photo from a plant's gallery (promotes next remaining photo to cover if needed).",
        {
            "plant_id": {"type": "string", "description": "Plant ID."},
            "photo_id": {"type": "integer", "description": "Photo ID from plant.photos."},
        },
        required=["plant_id", "photo_id"],
    ),
    _tool_def(
        "get_photo_image",
        "Retrieve an uploaded plant photo or guide image as an MCP image content block for visual inspection.",
        {
            "path": {
                "type": "string",
                "description": "Relative media path (photos/..., assets/thumbs/..., or assets/guides/...).",
            },
            "plant_id": {"type": "string", "description": "Plant ID (used when path is omitted)."},
            "photo_id": {"type": "integer", "description": "Optional photo ID from plant.photos (defaults to cover photo)."},
            "variant": {
                "type": "string",
                "enum": ["thumb", "full"],
                "description": "Image size when resolving by plant_id/photo_id (default: thumb).",
            },
        },
    ),
    # --- Guides & Guide Images (5) ---
    _tool_def(
        "list_guides",
        "List all care, pruning, and pest guides with their structured content.",
        {},
    ),
    _tool_def(
        "get_guide",
        "Fetch a single care, pruning, or pest guide by ID.",
        {
            "guide_id": {"type": "string", "description": "Guide ID / slug."},
        },
        required=["guide_id"],
    ),
    _tool_def(
        "upsert_guide",
        "Create or update a care, pruning, or pest guide (supports guide_type: 'care_note', 'pruning_tabs', or 'pest_alert').",
        {
            "title": {"type": "string", "description": "Guide title."},
            "id": {"type": "string", "description": "Optional guide slug (if matching an existing guide, updates it)."},
            "guide_type": {
                "type": "string",
                "enum": _GUIDE_TYPE_LIST,
                "description": "Guide renderer type (default: care_note).",
            },
            "plant_id": {"type": "string", "description": "Optional linked plant ID."},
            "subtitle": {"type": "string"},
            "timing": {"type": "string", "description": "Recommended season or timing window."},
            "badge": {"type": "string", "description": "Optional short alert/category badge."},
            "sort_order": {"type": "integer"},
            "content": {
                "type": "object",
                "description": "Structured guide content (tabs/care for pruning_tabs; thumb/full/steps for pest_alert; summary/steps/image/care for care_note).",
            },
        },
        required=["title"],
    ),
    _tool_def(
        "delete_guide",
        "Delete a care, pruning, or pest guide by ID.",
        {
            "guide_id": {"type": "string", "description": "Guide ID to delete."},
        },
        required=["guide_id"],
    ),
    _tool_def(
        "upload_guide_image",
        "Save an annotated pruning diagram or guide image into assets/guides/ and return its relative path for upsert_guide.",
        {
            "source_path": {
                "type": "string",
                "description": "Path to a local image file (JPEG, PNG, WebP, or HEIC).",
            },
            "content_base64": {
                "type": "string",
                "description": "Base64-encoded image bytes (or data:image/...;base64,... URL).",
            },
            "filename": {"type": "string", "description": "Optional filename hint (e.g. 'apple_pruning.jpg')."},
        },
    ),
    # --- Tasks (5) ---
    _tool_def(
        "list_tasks",
        "List garden tasks, care log history, zones, and plant summaries, optionally filtered by phase or completion.",
        {
            "phase": {
                "type": "string",
                "description": "Filter by phase: now, winter, spring, or all.",
            },
            "done": {
                "type": "boolean",
                "description": "Filter by completion status (true = completed, false = open).",
            },
        },
    ),
    _tool_def(
        "add_task",
        "Create a new garden task with optional plant link, alternate title, weather window, and guide link.",
        {
            "title": {"type": "string", "description": "Actionable task title."},
            "phase": {"type": "string", "enum": _PHASE_LIST, "description": "Timing phase (default: now)."},
            "zone_id": {"type": "string", "description": "Zone ID (default: general, or inferred from plant_id)."},
            "plant_id": {"type": "string", "description": "Optional plant ID."},
            "plant_label": {"type": "string", "description": "Optional display label."},
            "ru": {"type": "string", "description": "Optional alternate/local language title."},
            "notes": {"type": "string", "description": "Detailed care and child/pet safety notes."},
            "weather_window": {"type": "string", "description": "Required weather/temperature window."},
            "thumb": {"type": "string", "description": "Optional relative thumbnail path (e.g. from assets/thumbs/ or assets/guides/)."},
            "full_photo": {"type": "string", "description": "Optional relative full-res image path."},
            "thumb_cap": {"type": "string", "description": "Optional caption for the task photo."},
            "guide_link": {"type": "string", "description": "Relative guide link (e.g. 'guides.html#guide-my-guide')."},
            "guide_label": {"type": "string", "description": "Label for guide link."},
        },
        required=["title"],
    ),
    _tool_def(
        "update_task",
        "Edit fields on an existing garden task (title, phase, zone, plant, notes, weather_window, photos, guide_link, or done).",
        {
            "task_id": {"type": "integer", "description": "Task ID."},
            "title": {"type": "string"},
            "phase": {"type": "string", "enum": _PHASE_LIST},
            "zone_id": {"type": "string"},
            "plant_id": {"type": "string"},
            "plant_label": {"type": "string"},
            "ru": {"type": "string"},
            "notes": {"type": "string"},
            "weather_window": {"type": "string"},
            "thumb": {"type": "string"},
            "full_photo": {"type": "string"},
            "thumb_cap": {"type": "string"},
            "guide_link": {"type": "string"},
            "guide_label": {"type": "string"},
            "done": {"type": "boolean"},
        },
        required=["task_id"],
    ),
    _tool_def(
        "complete_task",
        "Mark a garden task done (or reopen it with done=false) and optionally record an entry in care_log.",
        {
            "task_id": {"type": "integer", "description": "Task ID."},
            "done": {"type": "boolean", "description": "Completion state (default: true)."},
            "log_care": {
                "type": "boolean",
                "description": "If true and done=true, also append a care_log entry.",
            },
            "product_dose": {"type": "string", "description": "Product and dose used (for care_log)."},
            "care_notes": {"type": "string", "description": "Care log observation notes."},
        },
        required=["task_id"],
    ),
    _tool_def(
        "delete_task",
        "Delete a garden task by ID.",
        {
            "task_id": {"type": "integer", "description": "Task ID."},
        },
        required=["task_id"],
    ),
    # --- Shopping (5) ---
    _tool_def(
        "list_shopping",
        "List garden shopping items, optionally filtered by category or bought status.",
        {
            "category": {
                "type": "string",
                "description": "Filter by category: treatments, tools, soil, other, or all.",
            },
            "bought": {
                "type": "boolean",
                "description": "Filter by purchase state (true = bought, false = needed).",
            },
        },
    ),
    _tool_def(
        "add_shopping_item",
        "Add a supply, treatment, tool, or amendment to the garden shopping list.",
        {
            "name": {"type": "string", "description": "Item name (include active ingredient for treatments)."},
            "category": {
                "type": "string",
                "enum": _SHOP_CAT_LIST,
                "description": "Shopping category (default: other).",
            },
            "when_needed": {"type": "string", "enum": _PHASE_LIST, "description": "When needed (default: winter)."},
            "ru": {"type": "string", "description": "Optional alternate/local store product name."},
            "qty": {"type": "string", "description": "Quantity needed."},
            "for_plant": {"type": "string", "description": "Target plant(s) or zone."},
            "plant_id": {"type": "string", "description": "Optional linked plant ID."},
            "notes": {"type": "string", "description": "Safety, pH, or application notes."},
        },
        required=["name"],
    ),
    _tool_def(
        "update_shopping_item",
        "Update fields on an existing shopping list item.",
        {
            "item_id": {"type": "integer", "description": "Shopping item ID."},
            "name": {"type": "string"},
            "category": {"type": "string", "enum": _SHOP_CAT_LIST},
            "when_needed": {"type": "string", "enum": _PHASE_LIST},
            "ru": {"type": "string"},
            "qty": {"type": "string"},
            "for_plant": {"type": "string"},
            "plant_id": {"type": "string"},
            "notes": {"type": "string"},
            "bought": {"type": "boolean"},
        },
        required=["item_id"],
    ),
    _tool_def(
        "mark_shopping_bought",
        "Mark a shopping item bought (or return it to needed with bought=false).",
        {
            "item_id": {"type": "integer", "description": "Shopping item ID."},
            "bought": {"type": "boolean", "description": "Purchase state (default: true)."},
        },
        required=["item_id"],
    ),
    _tool_def(
        "delete_shopping_item",
        "Delete a shopping list item by ID.",
        {
            "item_id": {"type": "integer", "description": "Shopping item ID."},
        },
        required=["item_id"],
    ),
    # --- Care Log (4) ---
    _tool_def(
        "list_care_log",
        "Query completed garden care history entries, optionally filtered by plant_id or date range.",
        {
            "plant_id": {"type": "string", "description": "Filter by linked plant ID."},
            "since": {"type": "string", "description": "Inclusive start date (YYYY-MM-DD)."},
            "until": {"type": "string", "description": "Inclusive end date (YYYY-MM-DD)."},
            "limit": {"type": "integer", "description": "Max entries to return (1-500, default 100)."},
        },
    ),
    _tool_def(
        "log_care",
        "Record completed garden care (spraying, pruning, feeding, inspection) with date and exact product/dose.",
        {
            "action": {"type": "string", "description": "What care action was performed."},
            "plant_id": {"type": "string", "description": "Optional plant ID."},
            "plant_label": {"type": "string", "description": "Plant or zone label (auto-filled from plant_id if omitted)."},
            "logged_date": {"type": "string", "description": "Date performed in YYYY-MM-DD format (defaults to today)."},
            "product_dose": {"type": "string", "description": "Exact product and dilution/dose applied."},
            "notes": {"type": "string", "description": "Observations, weather, or re-entry notes."},
            "task_id": {"type": "integer", "description": "Optional related task ID."},
        },
        required=["action"],
    ),
    _tool_def(
        "update_care_log",
        "Edit an existing care log entry (date, plant, action, product/dose, notes, or linked task).",
        {
            "entry_id": {"type": "integer", "description": "Care log entry ID."},
            "action": {"type": "string"},
            "plant_id": {"type": "string"},
            "plant_label": {"type": "string"},
            "logged_date": {"type": "string", "description": "Date performed in YYYY-MM-DD format."},
            "product_dose": {"type": "string"},
            "notes": {"type": "string"},
            "task_id": {"type": "integer"},
        },
        required=["entry_id"],
    ),
    _tool_def(
        "delete_care_log",
        "Delete a care log entry by ID.",
        {
            "entry_id": {"type": "integer", "description": "Care log entry ID."},
        },
        required=["entry_id"],
    ),
]

RESOURCE_DEFINITIONS: list[dict[str, str]] = [
    {
        "uri": "garden://summary",
        "name": "Garden Summary",
        "description": "High-level garden stats, profile, zone plant counts, urgent tasks, and grab-now shopping items.",
        "mimeType": "application/json",
    },
    {
        "uri": "garden://profile",
        "name": "Garden Profile",
        "description": "Garden name, location, climate & frost window, soil notes, and child/pet safety rules.",
        "mimeType": "application/json",
    },
    {
        "uri": "garden://zones",
        "name": "Garden Zones",
        "description": "All configured garden zones with plant counts.",
        "mimeType": "application/json",
    },
    {
        "uri": "garden://plants",
        "name": "Plant Catalog",
        "description": "All garden zones and plants with names, photo galleries, and reference links.",
        "mimeType": "application/json",
    },
    {
        "uri": "garden://guides",
        "name": "Care & Pruning Guides",
        "description": "All care, pruning, and pest alert guides.",
        "mimeType": "application/json",
    },
    {
        "uri": "garden://tasks",
        "name": "Tasks & Care Log",
        "description": "All garden tasks by phase along with completed care history log.",
        "mimeType": "application/json",
    },
    {
        "uri": "garden://shopping",
        "name": "Shopping List",
        "description": "Supplies to buy, categories, quantities, target plants, and purchase status.",
        "mimeType": "application/json",
    },
]


def _json_dumps(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _jsonrpc_result(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_error(req_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def _tool_success(payload: Any) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": _json_dumps(payload)}],
        "isError": False,
    }


def _tool_error(message: str) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": message}],
        "isError": True,
    }


def _require_str(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} is required")
    return value.strip()


def _require_int(value: Any, field_name: str) -> int:
    if isinstance(value, bool) or value is None or isinstance(value, float):
        raise ValueError(f"{field_name} must be an integer")
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be an integer") from exc


def _optional_bool(value: Any, field_name: str, default: bool | None = None) -> bool | None:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        low = value.strip().lower()
        if low in ("true", "1", "yes"):
            return True
        if low in ("false", "0", "no"):
            return False
    raise ValueError(f"{field_name} must be a boolean")


class _RawToolResult:
    """Wrapper returned by tools that provide custom MCP content blocks (e.g. image)."""

    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload


class MCPServer:
    """Transport-agnostic JSON-RPC 2.0 MCP handler backed by GardenStore."""

    def __init__(self, store: GardenStore, *, allow_source_path: bool = True) -> None:
        self.store = store
        self.allow_source_path = allow_source_path
        self._tool_handlers: dict[str, Callable[[dict[str, Any]], Any]] = {
            "get_garden_summary": self._tool_get_garden_summary,
            "get_garden_profile": self._tool_get_garden_profile,
            "update_garden_profile": self._tool_update_garden_profile,
            "list_zones": self._tool_list_zones,
            "add_zone": self._tool_add_zone,
            "update_zone": self._tool_update_zone,
            "delete_zone": self._tool_delete_zone,
            "list_plants": self._tool_list_plants,
            "get_plant": self._tool_get_plant,
            "add_plant": self._tool_add_plant,
            "update_plant": self._tool_update_plant,
            "delete_plant": self._tool_delete_plant,
            "add_plant_reference": self._tool_add_plant_reference,
            "delete_plant_reference": self._tool_delete_plant_reference,
            "add_plant_photo": self._tool_add_plant_photo,
            "update_plant_photo": self._tool_update_plant_photo,
            "set_plant_cover_photo": self._tool_set_plant_cover_photo,
            "delete_plant_photo": self._tool_delete_plant_photo,
            "get_photo_image": self._tool_get_photo_image,
            "list_guides": self._tool_list_guides,
            "get_guide": self._tool_get_guide,
            "upsert_guide": self._tool_upsert_guide,
            "delete_guide": self._tool_delete_guide,
            "upload_guide_image": self._tool_upload_guide_image,
            "list_tasks": self._tool_list_tasks,
            "add_task": self._tool_add_task,
            "update_task": self._tool_update_task,
            "complete_task": self._tool_complete_task,
            "delete_task": self._tool_delete_task,
            "list_shopping": self._tool_list_shopping,
            "add_shopping_item": self._tool_add_shopping_item,
            "update_shopping_item": self._tool_update_shopping_item,
            "mark_shopping_bought": self._tool_mark_shopping_bought,
            "delete_shopping_item": self._tool_delete_shopping_item,
            "list_care_log": self._tool_list_care_log,
            "log_care": self._tool_log_care,
            "update_care_log": self._tool_update_care_log,
            "delete_care_log": self._tool_delete_care_log,
        }

    def handle_payload(self, payload: Any) -> dict[str, Any] | list[dict[str, Any]] | None:
        """Handle a single JSON-RPC message dict or a JSON-RPC batch list."""
        if isinstance(payload, list):
            if not payload:
                return _jsonrpc_error(None, -32600, "Invalid Request: empty batch")
            responses = []
            for item in payload:
                resp = self.handle_message(item)
                if resp is not None:
                    responses.append(resp)
            return responses or None
        return self.handle_message(payload)

    def handle_message(self, msg: Any) -> dict[str, Any] | None:
        """Process one JSON-RPC 2.0 message; return None for notifications."""
        if not isinstance(msg, dict):
            return _jsonrpc_error(None, -32600, "Invalid Request: expected JSON object")

        has_id = "id" in msg
        req_id = msg.get("id")
        method = msg.get("method")

        if "jsonrpc" in msg and msg.get("jsonrpc") != "2.0":
            return _jsonrpc_error(req_id if has_id else None, -32600, "Invalid Request: jsonrpc must be '2.0'")

        if not isinstance(method, str) or not method.strip():
            if not has_id:
                return None
            return _jsonrpc_error(req_id, -32600, "Invalid Request: method is required")

        # JSON-RPC notifications (no 'id') and MCP notifications/* never emit a response
        if not has_id or method.startswith("notifications/"):
            return None

        raw_params = msg.get("params")
        if raw_params is None:
            params: dict[str, Any] = {}
        elif isinstance(raw_params, dict):
            params = raw_params
        else:
            return _jsonrpc_error(req_id, -32602, "Invalid params: expected object")

        if method == "initialize":
            return _jsonrpc_result(req_id, self._handle_initialize(params))
        if method == "ping":
            return _jsonrpc_result(req_id, {})
        if method == "tools/list":
            return _jsonrpc_result(req_id, {"tools": TOOL_DEFINITIONS})
        if method == "tools/call":
            return self._handle_tools_call(req_id, params)
        if method == "resources/list":
            return _jsonrpc_result(req_id, {"resources": RESOURCE_DEFINITIONS})
        if method == "resources/read":
            return self._handle_resources_read(req_id, params)

        return _jsonrpc_error(req_id, -32601, f"Method not found: {method}")

    def _handle_initialize(self, params: dict[str, Any]) -> dict[str, Any]:
        requested = params.get("protocolVersion")
        negotiated = requested if requested in SUPPORTED_PROTOCOL_VERSIONS else LATEST_PROTOCOL_VERSION
        return {
            "protocolVersion": negotiated,
            "capabilities": {
                "tools": {"listChanged": False},
                "resources": {"subscribe": False, "listChanged": False},
            },
            "serverInfo": SERVER_INFO,
            "instructions": SERVER_INSTRUCTIONS,
        }

    def _handle_tools_call(self, req_id: Any, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        if not isinstance(name, str) or not name.strip():
            return _jsonrpc_error(req_id, -32602, "Invalid params: tool 'name' is required")
        handler = self._tool_handlers.get(name)
        if handler is None:
            return _jsonrpc_error(req_id, -32602, f"Unknown tool: {name}")

        raw_args = params.get("arguments")
        if raw_args is None:
            args: dict[str, Any] = {}
        elif isinstance(raw_args, dict):
            args = raw_args
        else:
            return _jsonrpc_error(req_id, -32602, "Invalid params: 'arguments' must be an object")

        try:
            result = handler(args)
            if isinstance(result, _RawToolResult):
                return _jsonrpc_result(req_id, result.payload)
            return _jsonrpc_result(req_id, _tool_success(result))
        except ValueError as exc:
            return _jsonrpc_result(req_id, _tool_error(str(exc)))

    def _handle_resources_read(self, req_id: Any, params: dict[str, Any]) -> dict[str, Any]:
        uri = params.get("uri")
        if not isinstance(uri, str) or not uri.strip():
            return _jsonrpc_error(req_id, -32602, "Invalid params: resource 'uri' is required")

        if uri == "garden://summary":
            data: Any = self.store.get_summary()
        elif uri == "garden://profile":
            data = self.store.get_profile()
        elif uri == "garden://zones":
            data = {"zones": self.store.list_zones()}
        elif uri == "garden://plants":
            data = self.store.list_catalog()
        elif uri == "garden://guides":
            data = self.store.list_guides()
        elif uri == "garden://tasks":
            data = self.store.list_tasks()
        elif uri == "garden://shopping":
            data = self.store.list_shopping()
        else:
            return _jsonrpc_error(req_id, -32002, f"Resource not found: {uri}", data={"uri": uri})

        return _jsonrpc_result(
            req_id,
            {
                "contents": [
                    {
                        "uri": uri,
                        "mimeType": "application/json",
                        "text": _json_dumps(data),
                    }
                ]
            },
        )

    # --- Tool implementations ---

    def _tool_get_garden_summary(self, args: dict[str, Any]) -> dict[str, Any]:
        return self.store.get_summary()

    def _tool_get_garden_profile(self, args: dict[str, Any]) -> dict[str, Any]:
        return {"profile": self.store.get_profile()}

    def _tool_update_garden_profile(self, args: dict[str, Any]) -> dict[str, Any]:
        updates = args.get("updates")
        if not isinstance(updates, dict):
            raise ValueError("updates must be an object")
        return {"profile": self.store.update_profile(updates)}

    def _tool_list_zones(self, args: dict[str, Any]) -> dict[str, Any]:
        return {"zones": self.store.list_zones()}

    def _tool_add_zone(self, args: dict[str, Any]) -> dict[str, Any]:
        return self.store.add_zone(args)

    def _tool_update_zone(self, args: dict[str, Any]) -> dict[str, Any]:
        zone_id = _require_str(args.get("zone_id"), "zone_id")
        allowed = ("title", "ru", "num", "description", "sort_order")
        updates = {k: args[k] for k in allowed if k in args and args[k] is not None}
        updated = self.store.update_zone(zone_id, updates)
        if updated is None:
            raise ValueError(f"Zone not found: {zone_id}")
        return updated

    def _tool_delete_zone(self, args: dict[str, Any]) -> dict[str, Any]:
        zone_id = _require_str(args.get("zone_id"), "zone_id")
        if not self.store.delete_zone(zone_id):
            raise ValueError(f"Zone not found: {zone_id}")
        return {"deleted": zone_id}

    def _tool_list_plants(self, args: dict[str, Any]) -> dict[str, Any]:
        zone_id = args.get("zone_id")
        query = args.get("query") or ""
        return self.store.list_catalog(zone_id=zone_id, query=str(query))

    def _tool_get_plant(self, args: dict[str, Any]) -> dict[str, Any]:
        plant_id = _require_str(args.get("plant_id"), "plant_id")
        plant = self.store.get_plant(plant_id)
        if plant is None:
            raise ValueError(f"Plant not found: {plant_id}")
        return plant

    def _tool_add_plant(self, args: dict[str, Any]) -> dict[str, Any]:
        payload = dict(args)
        photo = payload.get("photo")
        if photo is not None:
            if not isinstance(photo, dict):
                raise ValueError("photo must be an object")
            if "data_bytes" in photo and not isinstance(photo["data_bytes"], (bytes, bytearray)):
                raise ValueError("Use content_base64 or source_path in photo")
            has_src = photo.get("source_path") is not None and str(photo.get("source_path")).strip() != ""
            has_b64 = photo.get("content_base64") is not None and str(photo.get("content_base64")).strip() != ""
            if has_src and not self.allow_source_path:
                raise ValueError("source_path is not allowed over HTTP MCP; provide content_base64 instead")
            if has_src and has_b64:
                raise ValueError("Provide either photo.source_path or photo.content_base64, not both")
        return self.store.add_plant(payload)

    def _tool_update_plant(self, args: dict[str, Any]) -> dict[str, Any]:
        plant_id = _require_str(args.get("plant_id"), "plant_id")
        allowed = (
            "name",
            "ru",
            "sci",
            "zone_id",
            "zone_label",
            "order_label",
            "sort_order",
            "status",
            "photo_label",
            "notes",
            "wiki",
        )
        updates = {k: args[k] for k in allowed if k in args and args[k] is not None}
        if "sort_order" in updates:
            updates["sort_order"] = _require_int(updates["sort_order"], "sort_order")
        updated = self.store.update_plant(plant_id, updates)
        if updated is None:
            raise ValueError(f"Plant not found: {plant_id}")
        return updated

    def _tool_delete_plant(self, args: dict[str, Any]) -> dict[str, Any]:
        plant_id = _require_str(args.get("plant_id"), "plant_id")
        if not self.store.delete_plant(plant_id):
            raise ValueError(f"Plant not found: {plant_id}")
        return {"deleted": plant_id}

    def _tool_add_plant_photo(self, args: dict[str, Any]) -> dict[str, Any]:
        plant_id = _require_str(args.get("plant_id"), "plant_id")
        source_path = args.get("source_path")
        content_base64 = args.get("content_base64")

        has_src = source_path is not None and str(source_path).strip() != ""
        has_b64 = content_base64 is not None and str(content_base64).strip() != ""
        if has_src and not self.allow_source_path:
            raise ValueError("source_path is not allowed over HTTP MCP; provide content_base64 instead")
        if has_src and has_b64:
            raise ValueError("Provide either source_path or content_base64, not both")

        data_bytes: bytes | None = None
        src_arg: str | None = None
        if has_b64:
            data_bytes = decode_base64_image(str(content_base64))
        elif source_path is not None:
            src_arg = str(source_path)

        filename = str(args["filename"]) if args.get("filename") is not None else "photo.jpg"
        taken_date = str(args.get("taken_date") or "")
        caption = str(args.get("caption") or "")
        set_cover = bool(_optional_bool(args.get("set_cover"), "set_cover", default=False))

        return self.store.add_plant_photo(
            plant_id,
            data_bytes=data_bytes,
            source_path=src_arg,
            filename=filename,
            taken_date=taken_date,
            caption=caption,
            set_cover=set_cover,
        )

    def _tool_update_plant_photo(self, args: dict[str, Any]) -> dict[str, Any]:
        plant_id = _require_str(args.get("plant_id"), "plant_id")
        photo_id = _require_int(args.get("photo_id"), "photo_id")
        patch: dict[str, Any] = {}
        if "caption" in args and args["caption"] is not None:
            patch["caption"] = args["caption"]
        if "taken_date" in args and args["taken_date"] is not None:
            patch["taken_date"] = args["taken_date"]
        if "sort_order" in args and args["sort_order"] is not None:
            patch["sort_order"] = _require_int(args["sort_order"], "sort_order")
        if "set_cover" in args and args["set_cover"] is not None:
            patch["set_cover"] = bool(_optional_bool(args["set_cover"], "set_cover", default=False))
        updated = self.store.update_plant_photo(plant_id, photo_id, patch)
        if updated is None:
            raise ValueError(f"Photo {photo_id} not found for plant {plant_id}")
        return updated

    def _tool_set_plant_cover_photo(self, args: dict[str, Any]) -> dict[str, Any]:
        plant_id = _require_str(args.get("plant_id"), "plant_id")
        photo_id = _require_int(args.get("photo_id"), "photo_id")
        if self.store.get_plant(plant_id) is None:
            raise ValueError(f"Plant not found: {plant_id}")
        photo = self.store.set_cover_photo(plant_id, photo_id)
        if photo is None:
            raise ValueError(f"Photo {photo_id} not found for plant {plant_id}")
        return photo

    def _tool_delete_plant_photo(self, args: dict[str, Any]) -> dict[str, Any]:
        plant_id = _require_str(args.get("plant_id"), "plant_id")
        photo_id = _require_int(args.get("photo_id"), "photo_id")
        if not self.store.delete_plant_photo(plant_id, photo_id):
            raise ValueError(f"Photo {photo_id} not found for plant {plant_id}")
        return {"deleted": photo_id, "plant_id": plant_id}

    def _tool_get_photo_image(self, args: dict[str, Any]) -> _RawToolResult:
        path = args.get("path")
        plant_id = args.get("plant_id")
        photo_id = _require_int(args["photo_id"], "photo_id") if args.get("photo_id") is not None else None
        variant = str(args.get("variant") or "thumb")
        img = self.store.read_media_image(
            path=str(path) if path is not None else None,
            plant_id=str(plant_id) if plant_id is not None else None,
            photo_id=photo_id,
            variant=variant,
        )
        meta = {
            "path": img["path"],
            "mime_type": img["mime_type"],
            "size_bytes": img["size_bytes"],
        }
        return _RawToolResult(
            {
                "content": [
                    {"type": "text", "text": _json_dumps(meta)},
                    {"type": "image", "data": img["data_base64"], "mimeType": img["mime_type"]},
                ],
                "isError": False,
            }
        )

    def _tool_add_plant_reference(self, args: dict[str, Any]) -> dict[str, Any]:
        plant_id = _require_str(args.get("plant_id"), "plant_id")
        url = _require_str(args.get("url"), "url")
        if "attribution" in args and args.get("attribution") is not None:
            attr = str(args["attribution"])
        else:
            attr = str(args.get("attr") or "")
        return self.store.add_plant_reference(plant_id, url, attr)

    def _tool_delete_plant_reference(self, args: dict[str, Any]) -> dict[str, Any]:
        plant_id = _require_str(args.get("plant_id"), "plant_id")
        ref_id = _require_int(args.get("ref_id"), "ref_id")
        if not self.store.delete_plant_reference(plant_id, ref_id):
            raise ValueError(f"Reference {ref_id} not found for plant {plant_id}")
        return {"deleted": ref_id, "plant_id": plant_id}

    def _tool_list_guides(self, args: dict[str, Any]) -> dict[str, Any]:
        return self.store.list_guides()

    def _tool_get_guide(self, args: dict[str, Any]) -> dict[str, Any]:
        guide_id = _require_str(args.get("guide_id"), "guide_id")
        guide = self.store.get_guide(guide_id)
        if guide is None:
            raise ValueError(f"Guide not found: {guide_id}")
        return guide

    def _tool_upsert_guide(self, args: dict[str, Any]) -> dict[str, Any]:
        return self.store.upsert_guide(args)

    def _tool_delete_guide(self, args: dict[str, Any]) -> dict[str, Any]:
        guide_id = _require_str(args.get("guide_id"), "guide_id")
        if not self.store.delete_guide(guide_id):
            raise ValueError(f"Guide not found: {guide_id}")
        return {"deleted": guide_id}

    def _tool_upload_guide_image(self, args: dict[str, Any]) -> dict[str, Any]:
        source_path = args.get("source_path")
        content_base64 = args.get("content_base64")
        has_src = source_path is not None and str(source_path).strip() != ""
        has_b64 = content_base64 is not None and str(content_base64).strip() != ""
        if has_src and not self.allow_source_path:
            raise ValueError("source_path is not allowed over HTTP MCP; provide content_base64 instead")
        if has_src and has_b64:
            raise ValueError("Provide either source_path or content_base64, not both")

        data_bytes: bytes | None = None
        src_arg: str | None = None
        if has_b64:
            data_bytes = decode_base64_image(str(content_base64))
        elif source_path is not None:
            src_arg = str(source_path)

        filename = str(args["filename"]) if args.get("filename") is not None else "guide.jpg"
        return self.store.save_guide_image(
            data_bytes=data_bytes,
            source_path=src_arg,
            filename=filename,
        )

    def _tool_list_tasks(self, args: dict[str, Any]) -> dict[str, Any]:
        phase = args.get("phase")
        done = _optional_bool(args.get("done"), "done", default=None)
        return self.store.list_tasks(phase=phase, done=done)

    def _tool_add_task(self, args: dict[str, Any]) -> dict[str, Any]:
        return self.store.add_task(args)

    def _tool_update_task(self, args: dict[str, Any]) -> dict[str, Any]:
        task_id = _require_int(args.get("task_id"), "task_id")
        allowed = (
            "title",
            "phase",
            "zone_id",
            "plant_id",
            "plant_label",
            "ru",
            "notes",
            "weather_window",
            "thumb",
            "full_photo",
            "thumb_cap",
            "guide_link",
            "guide_label",
        )
        updates: dict[str, Any] = {k: args[k] for k in allowed if k in args and args[k] is not None}
        if "done" in args and args["done"] is not None:
            updates["done"] = bool(_optional_bool(args["done"], "done", default=False))
        updated = self.store.update_task(task_id, updates)
        if updated is None:
            raise ValueError(f"Task not found: {task_id}")
        return updated

    def _tool_complete_task(self, args: dict[str, Any]) -> dict[str, Any]:
        task_id = _require_int(args.get("task_id"), "task_id")
        done = _optional_bool(args.get("done"), "done", default=True)
        log_care = _optional_bool(args.get("log_care"), "log_care", default=False)
        payload: dict[str, Any] = {"done": done, "log_care": log_care}
        if args.get("product_dose") is not None:
            payload["product_dose"] = str(args["product_dose"])
        if args.get("care_notes") is not None:
            payload["care_notes"] = str(args["care_notes"])
        updated = self.store.update_task(task_id, payload)
        if updated is None:
            raise ValueError(f"Task not found: {task_id}")
        return updated

    def _tool_delete_task(self, args: dict[str, Any]) -> dict[str, Any]:
        task_id = _require_int(args.get("task_id"), "task_id")
        if not self.store.delete_task(task_id):
            raise ValueError(f"Task not found: {task_id}")
        return {"deleted": task_id}

    def _tool_list_shopping(self, args: dict[str, Any]) -> dict[str, Any]:
        category = args.get("category")
        bought = _optional_bool(args.get("bought"), "bought", default=None)
        return self.store.list_shopping(category=category, bought=bought)

    def _tool_add_shopping_item(self, args: dict[str, Any]) -> dict[str, Any]:
        return self.store.add_shopping_item(args)

    def _tool_update_shopping_item(self, args: dict[str, Any]) -> dict[str, Any]:
        item_id = _require_int(args.get("item_id"), "item_id")
        allowed = ("name", "category", "when_needed", "ru", "qty", "for_plant", "plant_id", "notes")
        updates: dict[str, Any] = {k: args[k] for k in allowed if k in args and args[k] is not None}
        if "bought" in args and args["bought"] is not None:
            updates["bought"] = bool(_optional_bool(args["bought"], "bought", default=False))
        updated = self.store.update_shopping_item(item_id, updates)
        if updated is None:
            raise ValueError(f"Shopping item not found: {item_id}")
        return updated

    def _tool_mark_shopping_bought(self, args: dict[str, Any]) -> dict[str, Any]:
        item_id = _require_int(args.get("item_id"), "item_id")
        bought = _optional_bool(args.get("bought"), "bought", default=True)
        updated = self.store.update_shopping_item(item_id, {"bought": bought})
        if updated is None:
            raise ValueError(f"Shopping item not found: {item_id}")
        return updated

    def _tool_delete_shopping_item(self, args: dict[str, Any]) -> dict[str, Any]:
        item_id = _require_int(args.get("item_id"), "item_id")
        if not self.store.delete_shopping_item(item_id):
            raise ValueError(f"Shopping item not found: {item_id}")
        return {"deleted": item_id}

    def _tool_list_care_log(self, args: dict[str, Any]) -> dict[str, Any]:
        plant_id = args.get("plant_id")
        since = args.get("since")
        until = args.get("until")
        limit = _require_int(args["limit"], "limit") if args.get("limit") is not None else 100
        return self.store.list_care_log(plant_id=plant_id, since=since, until=until, limit=limit)

    def _tool_log_care(self, args: dict[str, Any]) -> dict[str, Any]:
        payload = dict(args)
        raw_date = str(payload.get("logged_date") or "").strip()
        if raw_date:
            try:
                datetime.date.fromisoformat(raw_date)
            except ValueError as exc:
                raise ValueError("logged_date must be in YYYY-MM-DD format") from exc
        return self.store.add_care_log(payload)

    def _tool_update_care_log(self, args: dict[str, Any]) -> dict[str, Any]:
        entry_id = _require_int(args.get("entry_id"), "entry_id")
        allowed = ("action", "plant_id", "plant_label", "logged_date", "product_dose", "notes", "task_id")
        updates = {k: args[k] for k in allowed if k in args and args[k] is not None}
        updated = self.store.update_care_log(entry_id, updates)
        if updated is None:
            raise ValueError(f"Care log entry not found: {entry_id}")
        return updated

    def _tool_delete_care_log(self, args: dict[str, Any]) -> dict[str, Any]:
        entry_id = _require_int(args.get("entry_id"), "entry_id")
        if not self.store.delete_care_log(entry_id):
            raise ValueError(f"Care log entry not found: {entry_id}")
        return {"deleted": entry_id}
