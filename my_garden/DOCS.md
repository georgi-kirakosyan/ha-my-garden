# My Garden — Home Assistant App

A visual plant catalog, seasonal care hub, dated photo archive, and full-featured **Model Context Protocol (MCP)** server backed by a single local SQLite database (`garden.db`).

![My Garden Overview Dashboard](https://raw.githubusercontent.com/georgi-kirakosyan/ha-my-garden/main/docs/screenshots/overview-dark.png)

## Features

- **Home Assistant Ingress UI** with a compact Frigate-style left icon rail on desktop, a fixed bottom tab bar on mobile, and **Dark / Light / Auto** theming:
  - **Overview:** live HA Tile stats, urgent task & shopping previews with instant check-off, zone cards, and garden profile/safety guardrails.
  - **Tasks To Do & Care Log:** seasonal action plan (`now`, `winter`, `spring`) with weather windows, photo thumbnails, guide links, and year-over-year completed treatment history.
  - **Things To Buy:** categorized supplies list (`treatments`, `tools`, `soil`, `other`) with timing filters, quantities, clipboard export, and purchase tracking.
  - **Care & Pruning Guides:** tabbed pruning diagrams, pest alerts, and care notes with full-screen lightbox zoom.
  - **Plant Catalog by Zone:** multi-photo galleries per plant (automatic 820 px thumbnails in `assets/thumbs/` and full-resolution originals in `photos/YYYY-MM-DD/`), web reference photo comparison, EN/Latin/note search, compact view toggle, and inline editing.
- **Full-Coverage MCP Server (`POST /mcp`):** manage every entity—profile, zones, plants, photos (including visual inspection via `get_photo_image`), reference links, guides, guide images, tasks, shopping items, and care logs—directly from AI assistants without touching SQLite manually.

### Visual Tour

#### Dark & Light Modes

| Overview (Dark Mode) | Overview (Light Mode) |
| :---: | :---: |
| ![Overview Dark](https://raw.githubusercontent.com/georgi-kirakosyan/ha-my-garden/main/docs/screenshots/overview-dark.png) | ![Overview Light](https://raw.githubusercontent.com/georgi-kirakosyan/ha-my-garden/main/docs/screenshots/overview-light.png) |

#### Tasks, Care Log & Shopping

| Tasks To Do & Care Log | Things To Buy |
| :---: | :---: |
| ![Tasks Dark](https://raw.githubusercontent.com/georgi-kirakosyan/ha-my-garden/main/docs/screenshots/tasks-dark.png) | ![Shopping Dark](https://raw.githubusercontent.com/georgi-kirakosyan/ha-my-garden/main/docs/screenshots/shopping-dark.png) |

#### Plant Catalog & Pruning Guides

| Plant Catalog by Zone | Care & Pruning Guides |
| :---: | :---: |
| ![Catalog Dark](https://raw.githubusercontent.com/georgi-kirakosyan/ha-my-garden/main/docs/screenshots/catalog-dark.png) | ![Guides Dark](https://raw.githubusercontent.com/georgi-kirakosyan/ha-my-garden/main/docs/screenshots/guides-dark.png) |

#### Mobile & Home Assistant Companion App

<img src="https://raw.githubusercontent.com/georgi-kirakosyan/ha-my-garden/main/docs/screenshots/mobile-dark.png" width="260" alt="Mobile layout with bottom navigation bar">

- **Navigation & Appearance:** Click the theme icon at the bottom of the left rail (or in the mobile topbar) to cycle **Auto → Dark → Light**; your preference is saved locally in the browser and syncs with your system/Home Assistant theme in `Auto` mode.

## Configuration

| Option | Default | Description |
| :--- | :--- | :--- |
| `garden_name` | `My Garden` | Default display title used on initial database setup (overridable in `garden_profile`). |
| `mcp_token` | *(empty)* | Optional Bearer token required for `POST /mcp` and direct non-Ingress requests on port `8080/tcp` (`Authorization: Bearer <token>`). Home Assistant Ingress and `/api/health` remain accessible automatically. |

### Enabling Remote MCP Access

1. In the App's **Configuration → Network** section, map container port `8080/tcp` to a host port (for example `8080`).
2. Set a strong random secret in **`mcp_token`** and restart the App. When set, direct non-Ingress access to port `8080/tcp` (both `/mcp` and `/api/*`/UI routes) requires `Authorization: Bearer <your-mcp-token>`, while Home Assistant Ingress and `/api/health` continue to work without a token.
3. Point your MCP client at `http://<home-assistant-ip>:8080/mcp` with header:
   ```text
   Authorization: Bearer <your-mcp-token>
   ```

Example MCP client configuration:

```json
{
  "mcpServers": {
    "my-garden": {
      "url": "http://homeassistant.local:8080/mcp",
      "headers": {
        "Authorization": "Bearer YOUR_MCP_TOKEN"
      }
    }
  }
}
```

## Persistent Data & Migration

The App maps `addon_config:rw`, which mounts at `/config` inside the container (and appears on your Home Assistant host under `/addon_configs/<repo_slug>_my_garden/`).

- `garden.db` — SQLite database
- `photos/YYYY-MM-DD/` — full-resolution uploaded plant photos
- `assets/thumbs/` — generated 820 px plant thumbnails
- `assets/guides/` — uploaded guide/pruning diagrams

To migrate an existing `garden.db` and media folders, stop the App, copy `garden.db`, `photos/`, and `assets/` into the mapped `/addon_configs/<repo_slug>_my_garden/` directory, and start the App again.

## MCP Capabilities

- **38 Tools:**
  - Profile: `get_garden_summary`, `get_garden_profile`, `update_garden_profile`
  - Zones: `list_zones`, `add_zone`, `update_zone`, `delete_zone`
  - Plants & References: `list_plants`, `get_plant`, `add_plant`, `update_plant`, `delete_plant`, `add_plant_reference`, `delete_plant_reference`
  - Plant Photos: `add_plant_photo`, `update_plant_photo`, `set_plant_cover_photo`, `delete_plant_photo`, `get_photo_image`
  - Guides: `list_guides`, `get_guide`, `upsert_guide`, `delete_guide`, `upload_guide_image`
  - Tasks: `list_tasks`, `add_task`, `update_task`, `complete_task`, `delete_task`
  - Shopping: `list_shopping`, `add_shopping_item`, `update_shopping_item`, `mark_shopping_bought`, `delete_shopping_item`
  - Care Log: `list_care_log`, `log_care`, `update_care_log`, `delete_care_log`
- **7 Resources:** `garden://summary`, `garden://profile`, `garden://zones`, `garden://plants`, `garden://guides`, `garden://tasks`, `garden://shopping`
