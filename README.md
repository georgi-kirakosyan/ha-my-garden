# My Garden — Home Assistant App & MCP Server

A self-hosted Home Assistant App (Add-on) and full-featured **Model Context Protocol (MCP)** server for managing your garden: visual plant catalog, dated seasonal photo galleries, care & pruning guides, seasonal task planner, shopping list, and treatment log—all persisted in a single local SQLite database (`garden.db`).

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
3. Ask your assistant to configure your garden profile (`update_garden_profile`), customize zones (`add_zone` / `update_zone`), catalog plants with photos (`add_plant` / `add_plant_photo`), publish pruning/pest guides (`upload_guide_image` + `upsert_guide`), and manage tasks, shopping items, and care logs.

See [`my_garden/DOCS.md`](./my_garden/DOCS.md) for the complete list of **36 MCP tools** and **7 MCP resources**.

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
