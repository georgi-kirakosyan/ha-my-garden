# My Garden — Home Assistant App

> **Turn your AI assistant into a gardener that actually knows your yard—right inside Home Assistant.**

Asking an AI how to prune a fruit tree or treat a pest works great once, until the advice disappears into an old chat thread by next season. **My Garden** is a self-hosted Home Assistant App (Add-on) with a built-in **Model Context Protocol (MCP)** server that gives your AI assistant a persistent, visual memory of *your* garden—and gives *you* a fast, native dashboard to act on it.

![My Garden Overview Dashboard](https://raw.githubusercontent.com/georgi-kirakosyan/ha-my-garden/main/docs/screenshots/overview-dark.png)

## Why My Garden?

- **AI that remembers your yard:** With 38 MCP tools, 7 resources, and photo inspection (`get_photo_image`), your assistant can inspect your plant photos, read your climate zone and safety notes, and review last year's treatments before advising.
- **From chat replies to a living workspace:** Your AI updates the app directly—cataloging plants by zone, publishing annotated pruning diagrams and pest alerts, queuing weather-windowed tasks, and adding supplies to your shopping list.
- **Built for outdoors & Home Assistant:** Frigate-style desktop rail, thumb-friendly mobile bottom bar in the HA Companion App, and **Auto → Dark → Light** theme switching right from the sidebar/header.
- **100% local, zero cloud lock-in:** Stored locally in one SQLite database (`garden.db`) and plain media folders.

## What's Inside

- **Overview:** Live stats, urgent task & shopping check-off, zone cards, and editable garden profile/safety guardrails.
- **Tasks To Do & Care Log:** Seasonal tasks (`now`, `winter`, `spring`) with weather windows, photos, guide links, and year-over-year treatment history.
- **Things To Buy:** Categorized supplies (`treatments`, `tools`, `soil`, `other`) with timing filters, quantities, clipboard export, and purchase tracking.
- **Care & Pruning Guides:** Tabbed pruning diagrams, pest alerts, and care notes with lightbox zoom.
- **Plant Catalog by Zone:** Multi-photo galleries (820 px thumbnails + dated full-resolution originals), web reference comparison, search, compact view, and inline editing.

## Screenshots

| Tasks To Do & Care Log | Things To Buy |
| :---: | :---: |
| ![Tasks Dark](https://raw.githubusercontent.com/georgi-kirakosyan/ha-my-garden/main/docs/screenshots/tasks-dark.png) | ![Shopping Dark](https://raw.githubusercontent.com/georgi-kirakosyan/ha-my-garden/main/docs/screenshots/shopping-dark.png) |

| Plant Catalog by Zone | Care & Pruning Guides |
| :---: | :---: |
| ![Catalog Dark](https://raw.githubusercontent.com/georgi-kirakosyan/ha-my-garden/main/docs/screenshots/catalog-dark.png) | ![Guides Dark](https://raw.githubusercontent.com/georgi-kirakosyan/ha-my-garden/main/docs/screenshots/guides-dark.png) |

| Light Mode | Mobile & HA Companion App |
| :---: | :---: |
| ![Overview Light](https://raw.githubusercontent.com/georgi-kirakosyan/ha-my-garden/main/docs/screenshots/overview-light.png) | <img src="https://raw.githubusercontent.com/georgi-kirakosyan/ha-my-garden/main/docs/screenshots/mobile-dark.png" width="220" alt="Mobile layout with bottom navigation bar"> |

## Configuration

| Option | Default | Description |
| :--- | :--- | :--- |
| `garden_name` | `My Garden` | Default display title on initial setup (overridable in the Overview profile). |
| `mcp_token` | *(empty)* | Bearer token protecting all direct non-Ingress requests on port `8080/tcp` (`/mcp`, `/api/*`, UI, media). Home Assistant Ingress and `/api/health` remain accessible automatically. |

### Enabling Remote MCP Access

1. Under **Configuration → Network**, map container port `8080/tcp` to a host port (e.g. `8080`).
2. Set a strong secret in **`mcp_token`** and restart the App. *(Leaving `mcp_token` empty while exposing port `8080/tcp` leaves the endpoint open on your local network.)*
3. Configure your MCP client:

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

> **Photo uploads over HTTP:** For security, HTTP `POST /mcp` photo/guide uploads require `content_base64` (local `source_path` reads are only allowed over stdio).

## Persistent Data & Migration

The App mounts `addon_config:rw` at `/config` (host path: `/addon_configs/<repo_slug>_my_garden/`):

- `garden.db` — SQLite database
- `photos/YYYY-MM-DD/` — full-resolution uploaded plant photos
- `assets/thumbs/` — generated 820 px plant thumbnails
- `assets/guides/` — uploaded guide/pruning diagrams

To migrate existing data, stop the App, copy `garden.db`, `photos/`, and `assets/` into `/addon_configs/<repo_slug>_my_garden/`, and start the App again.

## MCP Capabilities

- **38 Tools:**
  - **Profile:** `get_garden_summary`, `get_garden_profile`, `update_garden_profile`
  - **Zones:** `list_zones`, `add_zone`, `update_zone`, `delete_zone`
  - **Plants & References:** `list_plants`, `get_plant`, `add_plant`, `update_plant`, `delete_plant`, `add_plant_reference`, `delete_plant_reference`
  - **Plant Photos:** `add_plant_photo`, `update_plant_photo`, `set_plant_cover_photo`, `delete_plant_photo`, `get_photo_image`
  - **Guides:** `list_guides`, `get_guide`, `upsert_guide`, `delete_guide`, `upload_guide_image`
  - **Tasks:** `list_tasks`, `add_task`, `update_task`, `complete_task`, `delete_task`
  - **Shopping:** `list_shopping`, `add_shopping_item`, `update_shopping_item`, `mark_shopping_bought`, `delete_shopping_item`
  - **Care Log:** `list_care_log`, `log_care`, `update_care_log`, `delete_care_log`
- **7 Resources:** `garden://summary`, `garden://profile`, `garden://zones`, `garden://plants`, `garden://guides`, `garden://tasks`, `garden://shopping`
