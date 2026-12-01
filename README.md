# My Garden — Home Assistant App & MCP Server

A self-hosted Home Assistant App (Add-on) and full-featured **Model Context Protocol (MCP)** server for managing your garden: visual plant catalog, dated seasonal photo galleries, care & pruning guides, seasonal task planner, shopping list, and treatment log—all persisted in a single local SQLite database (`garden.db`).

<p align="center">
  <img src="./docs/screenshots/overview-dark.png" alt="My Garden Overview dashboard in Dark Mode inside Home Assistant" width="100%">
</p>

## Highlights

- **Native Frigate-in-HA Layout:** Slim `56px` left icon rail on desktop with hover tooltips, count badges, and a live SQLite indicator—automatically switching to a thumb-friendly bottom navigation bar on phones and the HA Companion App.
- **Dark / Light / Auto Theme:** Follows your Home Assistant / OS preference automatically or cycles `Auto → Dark → Light` with zero flash on load.
- **Ingress-First & Self-Contained:** Zero external runtime dependencies (Python 3 stdlib + optional Pillow/HEIC thumbnailing), relative URLs for seamless Home Assistant Ingress, and a single `garden.db` SQLite database.
- **Full-Coverage MCP Server (38 Tools & 7 Resources):** Let AI assistants catalog plants with photos, publish pruning diagrams, schedule seasonal tasks with weather windows, and log care history via `POST /mcp` or stdio.

---

## Interface Screenshots

### Overview — Dark & Light Themes

<table>
  <tr>
    <td width="50%" align="center">
      <strong>Dark Mode (Default HA / Frigate Style)</strong><br>
      <img src="./docs/screenshots/overview-dark.png" alt="Overview dashboard in Dark Mode">
    </td>
    <td width="50%" align="center">
      <strong>Light Mode</strong><br>
      <img src="./docs/screenshots/overview-light.png" alt="Overview dashboard in Light Mode">
    </td>
  </tr>
</table>

### Seasonal Tasks, Care Log & Shopping List

<table>
  <tr>
    <td width="50%" align="center">
      <strong>Tasks To Do &amp; Completed Care Log</strong><br>
      <img src="./docs/screenshots/tasks-dark.png" alt="Tasks To Do and Care History Log">
    </td>
    <td width="50%" align="center">
      <strong>Things To Buy</strong><br>
      <img src="./docs/screenshots/shopping-dark.png" alt="Categorized Shopping List">
    </td>
  </tr>
</table>

### Plant Catalog & Visual Care Guides

<table>
  <tr>
    <td width="50%" align="center">
      <strong>Plant Catalog by Zone (Multi-Photo &amp; Comparison)</strong><br>
      <img src="./docs/screenshots/catalog-dark.png" alt="Plant Catalog with dated local photos and inline controls">
    </td>
    <td width="50%" align="center">
      <strong>Care &amp; Pruning Guides</strong><br>
      <img src="./docs/screenshots/guides-dark.png" alt="Interactive Care and Pruning Guides with annotated diagrams">
    </td>
  </tr>
</table>

### Mobile & Home Assistant Companion App

<table>
  <tr>
    <td width="300" align="center">
      <img src="./docs/screenshots/mobile-dark.png" width="260" alt="Mobile layout with fixed bottom navigation bar">
    </td>
    <td valign="middle">
      <ul>
        <li><strong>Fixed Bottom Navigation Bar:</strong> One-tap thumb access to Home, Tasks, Buy, Guides, and Plants with live urgent badges.</li>
        <li><strong>Compact Contextual Topbar:</strong> Quick jump to Urgent tasks, Catalog, and an inline Dark/Light/Auto toggle right in the header.</li>
        <li><strong>Touch-Friendly Cards:</strong> Responsive single-column HA Tile cards, task checkboxes, and swipeable photo thumbnail strips.</li>
      </ul>
    </td>
  </tr>
</table>

---

## Installing in Home Assistant

1. In Home Assistant, open **Settings → Apps → App Store** (or **Add-ons → Add-on Store**).
2. Click the **`⋮`** menu in the top-right corner and select **Repositories**.
3. Add this repository URL:
   ```text
   https://github.com/georgi-kirakosyan/ha-my-garden
   ```
4. Find **My Garden** in the store, click **Install**, and start it.
5. Open **My Garden** directly in the Home Assistant sidebar via **Ingress**.

> **Note for first-time GHCR publishing:** GitHub Actions publishes multi-architecture container images (`linux/amd64`, `linux/arm64`) to `ghcr.io/georgi-kirakosyan/ha-my-garden`. Make sure the package visibility on GitHub Packages is set to **Public** so Home Assistant can pull it without credentials.

## Connecting AI Assistants via MCP

Everything in the app can be read, created, updated, and organized through the built-in MCP server (`POST /mcp` over HTTP or `mcp_server.py` over stdio):

1. In the Home Assistant App configuration, set **`mcp_token`** to a strong secret and expose port **`8080/tcp`** in the **Network** section.
2. Connect your MCP client to `http://<home-assistant-ip>:8080/mcp` with `Authorization: Bearer <mcp_token>`.
3. Ask your assistant to configure your garden profile (`update_garden_profile`), customize zones (`add_zone` / `update_zone`), catalog plants with photos (`add_plant` / `add_plant_photo`), inspect uploaded photos (`get_photo_image`), publish pruning/pest guides (`upload_guide_image` + `upsert_guide`), and manage tasks, shopping items, and care logs.

See [`my_garden/DOCS.md`](./my_garden/DOCS.md) for the complete list of **38 MCP tools** and **7 MCP resources**.

## Local Development

Run locally with Python 3 (zero required external packages; install `Pillow` and `pillow-heif` for JPEG/HEIC thumbnailing on Linux):

```bash
python3 my_garden/app/server.py --data-dir ./dev_data --no-open
```

Run the automated test suite and frontend syntax check:

```bash
python3 -W default -m unittest discover -s my_garden/app/tests -v && node --check my_garden/app/static/app.js
```

Build and test the container locally:

```bash
docker build -t ha-my-garden:dev ./my_garden
docker run --rm -p 8080:8080 -v "$(pwd)/dev_data:/config" ha-my-garden:dev
```
