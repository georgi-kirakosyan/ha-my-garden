# My Garden — Home Assistant App & MCP Server

> **Turn your AI assistant into a gardener that actually knows your yard—right inside Home Assistant.**

Asking an AI how to prune a fruit tree or treat a pest works great once, until the advice disappears into an old chat thread by next season. **My Garden** is a self-hosted Home Assistant App (Add-on) with a built-in **Model Context Protocol (MCP)** server that gives your AI assistant a persistent, visual memory of *your* garden—and gives *you* a fast, native dashboard to act on it.

<p align="center">
  <img src="./docs/screenshots/overview-dark.png" alt="My Garden Overview dashboard in Dark Mode inside Home Assistant" width="100%">
</p>

## Why My Garden?

- **AI that remembers your yard:** With 38 MCP tools, 7 resources, and photo inspection (`get_photo_image`), your assistant can look at your plant photos, check your climate zone and safety notes, and review last year's treatments before advising.
- **From chat replies to a living workspace:** Instead of leaving plans in chat history, your AI updates the app directly—cataloging plants by zone, publishing annotated pruning diagrams and pest alerts, queuing weather-windowed tasks, and filling your shopping list.
- **Built for Home Assistant & outdoors:** Native Frigate-style icon rail on desktop, thumb-friendly bottom nav in the HA Companion App, Dark/Light/Auto theme, and zero-login Ingress access—open it with pruning shears in hand and check things off.
- **100% local & lightweight:** Everything lives in one SQLite database (`garden.db`) plus dated local photo folders—no cloud account, no lock-in, and a lean Python 3 stdlib runtime (optional Pillow/HEIC thumbnails).

## Screenshots

<table>
  <tr>
    <td width="50%" align="center">
      <strong>Tasks To Do &amp; Care Log</strong><br>
      <img src="./docs/screenshots/tasks-dark.png" alt="Tasks To Do and Care History Log">
    </td>
    <td width="50%" align="center">
      <strong>Things To Buy</strong><br>
      <img src="./docs/screenshots/shopping-dark.png" alt="Categorized Shopping List">
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <strong>Plant Catalog by Zone</strong><br>
      <img src="./docs/screenshots/catalog-dark.png" alt="Plant Catalog with dated local photos and inline controls">
    </td>
    <td width="50%" align="center">
      <strong>Care &amp; Pruning Guides</strong><br>
      <img src="./docs/screenshots/guides-dark.png" alt="Interactive Care and Pruning Guides with annotated diagrams">
    </td>
  </tr>
</table>

<table>
  <tr>
    <td width="64%" align="center">
      <strong>Light Mode</strong><br>
      <img src="./docs/screenshots/overview-light.png" alt="Overview dashboard in Light Mode">
    </td>
    <td width="36%" align="center">
      <strong>Mobile &amp; HA Companion App</strong><br>
      <img src="./docs/screenshots/mobile-dark.png" width="230" alt="Mobile layout with fixed bottom navigation bar">
    </td>
  </tr>
</table>

## Installing in Home Assistant

[![Add Repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fgeorgi-kirakosyan%2Fha-my-garden)

Or add it manually:

1. Open **Settings → Apps → App Store** (or **Add-ons → Add-on Store**) → **`⋮`** → **Repositories**.
2. Add `https://github.com/georgi-kirakosyan/ha-my-garden`.
3. Install and start **My Garden**, then open it from your Home Assistant sidebar via **Ingress**.

## Connecting AI Assistants (MCP)

1. In the App's **Configuration**, set a strong **`mcp_token`** and map port **`8080/tcp`** under **Network**, then restart.
2. Point your MCP client at `http://<home-assistant-ip>:8080/mcp` with `Authorization: Bearer <mcp_token>`.

**Example things to ask your assistant:**

- *"Set up my garden profile for USDA Zone 8b and organize my zones."*
- *"Look at the latest photo of my Honeycrisp Apple, publish a winter pruning guide with cut steps, and schedule a task for the next dry day above 2 °C."*
- *"Check what we sprayed last spring and add any supplies I'm missing to my shopping list."*

See [`my_garden/DOCS.md`](./my_garden/DOCS.md) for the MCP client JSON snippet, configuration details, and the complete list of **38 tools** and **7 resources**.

## Local Development

```bash
# Run web UI + HTTP MCP locally (Python 3 stdlib; optional Pillow & pillow-heif for JPEG/HEIC thumbnails)
python3 my_garden/app/server.py --data-dir ./dev_data --no-open

# Run MCP over stdio
python3 my_garden/app/mcp_server.py --data-dir ./dev_data

# Run tests & frontend syntax check
python3 -W default -m unittest discover -s my_garden/app/tests -v && node --check my_garden/app/static/app.js

# Build & run container
docker build -t ha-my-garden:dev ./my_garden
docker run --rm -p 8080:8080 -v "$(pwd)/dev_data:/config" ha-my-garden:dev
```

## License

[MIT](./LICENSE)
