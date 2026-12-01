"""Automated tests for My Garden Home Assistant App storage, REST API, MCP server, and Ingress UI."""

from __future__ import annotations

import base64
import http.client
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parents[1]
HA_ADDON_DIR = APP_DIR.parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from db_init import init_db, resolve_paths  # noqa: E402
from garden_store import GardenStore  # noqa: E402
from mcp_tools import RESOURCE_DEFINITIONS, TOOL_DEFINITIONS  # noqa: E402
from server import create_server  # noqa: E402

# Valid minimal 1x1 JPEG image bytes
VALID_JPEG_BYTES = base64.b64decode(
    "/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wgALCAABAAEBAREA/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxA="
)
# Valid minimal 1x1 PNG image bytes
VALID_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def _http_request(
    url: str,
    *,
    method: str = "GET",
    payload: Any | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    data = None
    req_headers = dict(headers or {})
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, method=method, headers=req_headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as err:
        with err:
            return err.code, dict(err.headers), err.read()


class GardenDatabaseAndStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_clean_init_and_idempotent_reinit(self) -> None:
        resolved_data, resolved_db = resolve_paths(data_dir=self.data_dir)
        self.assertEqual(resolved_data, self.data_dir.resolve())
        self.assertEqual(resolved_db, self.data_dir.resolve() / "garden.db")

        out_db = init_db(db_path=resolved_db, data_dir=resolved_data)
        self.assertEqual(out_db, resolved_db)
        self.assertTrue(out_db.is_file())

        store = GardenStore(data_dir=self.data_dir)
        summary = store.get_summary()
        self.assertEqual(summary["counts"]["total_zones"], 4)
        self.assertEqual(summary["counts"]["total_plants"], 0)
        self.assertEqual(summary["counts"]["total_tasks"], 0)
        self.assertEqual(summary["counts"]["total_shopping"], 0)
        self.assertEqual(summary["counts"]["total_guides"], 0)
        self.assertEqual(summary["profile"]["garden_name"], "My Garden")

        # Delete a starter zone and ensure re-init does NOT re-seed it
        self.assertTrue(store.delete_zone("patio"))
        init_db(db_path=resolved_db, data_dir=resolved_data)
        self.assertEqual(len(store.list_zones()), 3)

    def test_legacy_backfill_and_guide_link_normalization(self) -> None:
        db_path = self.data_dir / "garden.db"
        init_db(db_path=db_path, data_dir=self.data_dir)
        conn = sqlite3.connect(db_path)
        try:
            with conn:
                conn.execute(
                    """INSERT INTO plants (
                        id, sort_order, zone_id, zone_label, order_label, name, ru, sci,
                        status, photo_label, local_thumb, local_full, notes, wiki
                       ) VALUES (?, 1, 'trees', 'Trees & Shrubs', 'Tree 1', 'Apple', '', 'Malus domestica',
                                 'Confirmed', 'Spring photo', 'assets/thumbs/apple.jpg', 'photos/2026-04-10/apple.jpg',
                                 'Healthy tree', '')""",
                    ("apple",),
                )
                conn.execute(
                    """INSERT INTO tasks (phase, title, guide_link)
                       VALUES ('now', 'Prune apple', '/guides?tab=0#guide-apple')"""
                )
        finally:
            conn.close()

        init_db(db_path=db_path, data_dir=self.data_dir)
        store = GardenStore(data_dir=self.data_dir)
        apple = store.get_plant("apple")
        self.assertIsNotNone(apple)
        self.assertEqual(len(apple["photos"]), 1)
        self.assertEqual(apple["photos"][0]["taken_date"], "2026-04-10")
        self.assertEqual(apple["photos"][0]["is_cover"], 1)

        tasks = store.list_tasks()["tasks"]
        self.assertEqual(tasks[0]["guide_link"], "guides.html?tab=0#guide-apple")

    def test_profile_and_zone_crud(self) -> None:
        store = GardenStore(data_dir=self.data_dir)
        updated = store.update_profile(
            {
                "garden_name": "Sunny Backyard",
                "location": "Portland, OR",
                "climate": "USDA Zone 8b",
                "custom_note": "Rain barrel near shed",
            }
        )
        self.assertEqual(updated["garden_name"], "Sunny Backyard")
        self.assertEqual(updated["location"], "Portland, OR")
        self.assertEqual(updated["custom_note"], "Rain barrel near shed")

        cleared = store.update_profile({"custom_note": None, "location": None})
        self.assertNotIn("custom_note", cleared)
        self.assertEqual(cleared["location"], "")

        zone = store.add_zone({"title": "Greenhouse", "description": "Seedlings and citrus"})
        self.assertEqual(zone["id"], "greenhouse")
        self.assertEqual(zone["num"], "05")

        zone_u = store.update_zone("greenhouse", {"title": "Warm Greenhouse", "num": "09"})
        self.assertEqual(zone_u["title"], "Warm Greenhouse")
        self.assertEqual(zone_u["num"], "09")

        # Cannot delete non-empty zone
        store.add_plant({"name": "Meyer Lemon", "zone_id": "greenhouse"})
        with self.assertRaises(ValueError):
            store.delete_zone("greenhouse")

        # Delete plant then delete zone succeeds
        self.assertTrue(store.delete_plant("meyer-lemon"))
        self.assertTrue(store.delete_zone("greenhouse"))

    def test_plant_photo_ref_guide_and_care_crud(self) -> None:
        store = GardenStore(data_dir=self.data_dir)
        plant = store.add_plant(
            {
                "name": "Heirloom Tomato",
                "zone_id": "beds",
                "sci": "Solanum lycopersicum",
                "status": "Confirmed",
                "ref_url": "https://example.org/tomato.jpg",
                "ref_attr": "CC-BY",
                "photo": {
                    "data_bytes": VALID_PNG_BYTES,
                    "filename": "tomato_seedling.png",
                    "taken_date": "2026-05-01",
                    "caption": "Seedling stage",
                },
            }
        )
        pid = plant["id"]
        self.assertEqual(len(plant["photos"]), 1)
        self.assertEqual(len(plant["refs"]), 1)
        first_photo_id = plant["photos"][0]["id"]
        ref_id = plant["refs"][0]["id"]

        # Second photo + cover switch + update + delete
        second = store.add_plant_photo(
            pid,
            data_bytes=VALID_JPEG_BYTES,
            filename="tomato_fruit.jpg",
            taken_date="2026-07-15",
            caption="First fruit set",
            set_cover=True,
        )
        self.assertEqual(second["is_cover"], 1)
        edited_photo = store.update_plant_photo(pid, first_photo_id, {"caption": "Updated seedling", "set_cover": True})
        self.assertEqual(edited_photo["caption"], "Updated seedling")
        self.assertEqual(edited_photo["is_cover"], 1)
        self.assertTrue(store.delete_plant_photo(pid, second["id"]))

        # Reference delete
        self.assertTrue(store.delete_plant_reference(pid, ref_id))
        self.assertEqual(len(store.get_plant(pid)["refs"]), 0)

        # Path traversal rejection on source_path
        with self.assertRaises(ValueError):
            store.add_plant_photo(pid, source_path="../etc/passwd")

        # Guide image + guide CRUD
        img_info = store.save_guide_image(data_bytes=VALID_PNG_BYTES, filename="tomato_trellis.png")
        self.assertTrue(img_info["path"].startswith("assets/guides/"))
        self.assertTrue((self.data_dir / img_info["path"]).is_file())

        guide = store.upsert_guide(
            {
                "title": "Tomato Pruning & Staking",
                "guide_type": "care_note",
                "plant_id": pid,
                "timing": "Summer",
                "content": {
                    "image": img_info["path"],
                    "summary": "Pinch suckers and stake weekly.",
                    "steps": ["Tie main stem", "Remove lower suckers"],
                },
            }
        )
        self.assertEqual(guide["id"], "tomato-pruning-staking")
        self.assertEqual(store.get_guide(guide["id"])["plant_id"], pid)

        with self.assertRaises(ValueError):
            store.upsert_guide({"title": "Bad Guide", "guide_type": "unknown_type"})

        # Task + Shopping + Care Log CRUD
        task = store.add_task({"title": "Feed tomatoes", "phase": "spring", "plant_id": pid})
        done_task = store.update_task(
            task["id"],
            {"done": True, "log_care": True, "product_dose": "Compost tea 1:10", "care_notes": "Watered morning"},
        )
        self.assertEqual(done_task["done"], 1)
        logs = store.list_care_log(plant_id=pid)["care_log"]
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["product_dose"], "Compost tea 1:10")
        updated_log = store.update_care_log(
            logs[0]["id"],
            {"product_dose": "Compost tea 1:15", "notes": "Watered evening"},
        )
        self.assertEqual(updated_log["product_dose"], "Compost tea 1:15")
        self.assertEqual(updated_log["notes"], "Watered evening")
        self.assertTrue(store.delete_care_log(logs[0]["id"]))
        self.assertTrue(store.delete_task(task["id"]))

        item = store.add_shopping_item({"name": "Twine", "category": "tools", "plant_id": pid})
        bought = store.update_shopping_item(item["id"], {"bought": True, "qty": "2 rolls"})
        self.assertEqual(bought["bought"], 1)
        self.assertEqual(bought["qty"], "2 rolls")
        self.assertTrue(store.delete_shopping_item(item["id"]))
        self.assertTrue(store.delete_guide(guide["id"]))
        self.assertTrue(store.delete_plant(pid))

    def test_strict_validation_url_xss_and_guide_image_cleanup(self) -> None:
        store = GardenStore(data_dir=self.data_dir)
        plant = store.add_plant({"name": "Rosemary", "zone_id": "patio"})
        pid = plant["id"]

        # URL scheme XSS rejection
        for bad_url in ("javascript:alert(1)", "data:text/html,<script>", "//evil.example/x", "http://bad\nurl"):
            with self.assertRaises(ValueError):
                store.add_task({"title": "Bad guide link", "guide_link": bad_url})
            with self.assertRaises(ValueError):
                store.add_plant({"name": "Bad Wiki", "zone_id": "patio", "wiki": bad_url})
            with self.assertRaises(ValueError):
                store.upsert_guide({"title": "Bad Image", "guide_type": "care_note", "content": {"image": bad_url}})
            with self.assertRaises(ValueError):
                store.upsert_guide(
                    {
                        "title": "Bad Tab Image",
                        "guide_type": "pruning_tabs",
                        "content": {"tabs": [{"label": "T1", "original": bad_url}]},
                    }
                )

        # Strict enum and foreign-key rejection
        with self.assertRaises(ValueError):
            store.update_plant(pid, {"status": ""})
        with self.assertRaises(ValueError):
            store.add_task({"title": "Bad phase", "phase": "autumn"})
        task = store.add_task({"title": "Valid task", "phase": "now", "plant_id": pid})
        with self.assertRaises(ValueError):
            store.update_task(task["id"], {"phase": "invalid"})
        with self.assertRaises(ValueError):
            store.add_task({"title": "Missing plant", "plant_id": "nonexistent-plant"})
        with self.assertRaises(ValueError):
            store.update_task(task["id"], {"plant_id": "nonexistent-plant"})
        with self.assertRaises(ValueError):
            store.add_shopping_item({"name": "Bad cat", "category": "snacks"})
        with self.assertRaises(ValueError):
            store.add_shopping_item({"name": "Bad when", "when_needed": "later"})
        with self.assertRaises(ValueError):
            store.add_shopping_item({"name": "Missing plant", "plant_id": "nonexistent-plant"})
        item = store.add_shopping_item({"name": "Good item", "category": "tools", "when_needed": "now"})
        with self.assertRaises(ValueError):
            store.update_shopping_item(item["id"], {"category": "invalid"})
        with self.assertRaises(ValueError):
            store.add_care_log({"action": "Watered", "plant_id": "nonexistent-plant"})
        with self.assertRaises(ValueError):
            store.add_care_log({"action": "Watered", "task_id": 999999})
        log_entry = store.add_care_log({"action": "Watered", "plant_id": pid, "task_id": task["id"]})
        with self.assertRaises(ValueError):
            store.update_care_log(log_entry["id"], {"task_id": 999999})

        # Orphaned guide image cleanup on replacement and deletion
        img1 = store.save_guide_image(data_bytes=VALID_PNG_BYTES, filename="diag1.png")
        img2 = store.save_guide_image(data_bytes=VALID_JPEG_BYTES, filename="diag2.jpg")
        path1 = self.data_dir / img1["path"]
        path2 = self.data_dir / img2["path"]
        self.assertTrue(path1.is_file())
        self.assertTrue(path2.is_file())

        store.upsert_guide(
            {
                "id": "rosemary-prune",
                "title": "Rosemary Pruning",
                "guide_type": "care_note",
                "content": {"image": img1["path"], "steps": ["Trim tips"]},
            }
        )
        self.assertTrue(path1.is_file())

        # Replace img1 with img2 -> img1 should be removed
        store.upsert_guide(
            {
                "id": "rosemary-prune",
                "title": "Rosemary Pruning",
                "guide_type": "care_note",
                "content": {"image": img2["path"], "steps": ["Trim tips"]},
            }
        )
        self.assertFalse(path1.is_file())
        self.assertTrue(path2.is_file())

        # Delete guide -> img2 should be removed
        self.assertTrue(store.delete_guide("rosemary-prune"))
        self.assertFalse(path2.is_file())


class GardenHttpAndMcpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.tmp.name)
        self.store = GardenStore(data_dir=self.data_dir)
        self.token = "secret-mcp-token-123"
        self.httpd = create_server(host="127.0.0.1", port=0, store=self.store, mcp_token=self.token)
        self.port = self.httpd.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=3)
        self.tmp.cleanup()

    def test_rest_endpoints_full_lifecycle(self) -> None:
        status, _, body = _http_request(f"{self.base_url}/api/health")
        self.assertEqual(status, 200)
        health = json.loads(body)
        self.assertEqual(health["status"], "ok")
        self.assertEqual(health["zones"], 4)

        # Profile REST
        status, _, body = _http_request(
            f"{self.base_url}/api/profile",
            method="PATCH",
            payload={"garden_name": "Herb Courtyard", "location": "Austin, TX"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["profile"]["garden_name"], "Herb Courtyard")

        # Zone REST
        status, _, body = _http_request(
            f"{self.base_url}/api/zones",
            method="POST",
            payload={"title": "Herb Spiral"},
        )
        self.assertEqual(status, 201)
        self.assertEqual(json.loads(body)["zone"]["id"], "herb-spiral")

        # Guide image upload + guide PUT/GET/DELETE
        status, _, body = _http_request(
            f"{self.base_url}/api/guides/images",
            method="POST",
            payload={
                "content_base64": base64.b64encode(VALID_JPEG_BYTES).decode("ascii"),
                "filename": "herb_diagram.jpg",
            },
        )
        self.assertEqual(status, 201)
        img_path = json.loads(body)["path"]

        status, _, body = _http_request(
            f"{self.base_url}/api/guides/herb-care",
            method="PUT",
            payload={"title": "Herb Pruning", "guide_type": "care_note", "content": {"image": img_path}},
        )
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["guide"]["id"], "herb-care")

        status, _, body = _http_request(f"{self.base_url}/api/guides/herb-care")
        self.assertEqual(status, 200)

        # Served guide image
        status, _, _ = _http_request(f"{self.base_url}/{img_path}")
        self.assertEqual(status, 200)

        # Cleanup
        status, _, _ = _http_request(f"{self.base_url}/api/guides/herb-care", method="DELETE")
        self.assertEqual(status, 200)
        status, _, _ = _http_request(f"{self.base_url}/api/zones/herb-spiral", method="DELETE")
        self.assertEqual(status, 200)

        # Care log REST PATCH
        status, _, body = _http_request(
            f"{self.base_url}/api/care-log",
            method="POST",
            payload={"action": "Watered herbs", "logged_date": "2026-06-10"},
        )
        self.assertEqual(status, 201)
        log_id = json.loads(body)["entry"]["id"]
        status, _, body = _http_request(
            f"{self.base_url}/api/care-log/{log_id}",
            method="PATCH",
            payload={"product_dose": "Rainwater 2 L", "notes": "Updated via PATCH"},
        )
        self.assertEqual(status, 200)
        patched_log = json.loads(body)["entry"]
        self.assertEqual(patched_log["product_dose"], "Rainwater 2 L")
        self.assertEqual(patched_log["notes"], "Updated via PATCH")
        status, _, _ = _http_request(f"{self.base_url}/api/care-log/{log_id}", method="DELETE")
        self.assertEqual(status, 200)

    def test_mcp_http_auth_tools_and_resources(self) -> None:
        # Unauthorized without Bearer token
        status, _, _ = _http_request(
            f"{self.base_url}/mcp",
            method="POST",
            payload={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        )
        self.assertEqual(status, 401)

        headers = {"Authorization": f"Bearer {self.token}"}

        # Initialize + tools/list + resources/list
        status, _, body = _http_request(
            f"{self.base_url}/mcp",
            method="POST",
            headers=headers,
            payload={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
        )
        self.assertEqual(status, 200)
        init_res = json.loads(body)["result"]
        self.assertEqual(init_res["serverInfo"]["name"], "my-garden-mcp")

        status, _, body = _http_request(
            f"{self.base_url}/mcp",
            method="POST",
            headers=headers,
            payload={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        )
        tools = json.loads(body)["result"]["tools"]
        self.assertEqual(len(tools), len(TOOL_DEFINITIONS))
        self.assertEqual(len(tools), 38)

        status, _, body = _http_request(
            f"{self.base_url}/mcp",
            method="POST",
            headers=headers,
            payload={"jsonrpc": "2.0", "id": 3, "method": "resources/list"},
        )
        resources = json.loads(body)["result"]["resources"]
        self.assertEqual(len(resources), len(RESOURCE_DEFINITIONS))
        self.assertEqual(len(resources), 7)

        # End-to-end MCP tool flow: profile -> zone -> plant -> photo -> guide -> task -> care log -> read resource
        calls = [
            ("update_garden_profile", {"updates": {"garden_name": "MCP Garden", "location": "Berlin"}}),
            ("add_zone", {"id": "balcony", "title": "Balcony Pots"}),
            ("add_plant", {"id": "basil", "name": "Sweet Basil", "zone_id": "balcony", "sci": "Ocimum basilicum"}),
            (
                "add_plant_photo",
                {
                    "plant_id": "basil",
                    "content_base64": base64.b64encode(VALID_PNG_BYTES).decode("ascii"),
                    "filename": "basil.png",
                    "taken_date": "2026-06-01",
                    "caption": "Fresh leaves",
                },
            ),
            (
                "upload_guide_image",
                {
                    "content_base64": base64.b64encode(VALID_JPEG_BYTES).decode("ascii"),
                    "filename": "pinch_basil.jpg",
                },
            ),
            (
                "upsert_guide",
                {
                    "id": "basil-pinch",
                    "title": "How to Pinch Basil",
                    "guide_type": "care_note",
                    "plant_id": "basil",
                    "content": {"summary": "Pinch above second leaf node.", "steps": ["Snip above node"]},
                },
            ),
            ("add_task", {"title": "Pinch basil tips", "phase": "spring", "plant_id": "basil"}),
            ("add_shopping_item", {"name": "Organic liquid kelp", "category": "soil", "plant_id": "basil"}),
            ("log_care", {"action": "Watered basil", "plant_id": "basil", "logged_date": "2026-06-02"}),
        ]
        results_by_tool: dict[str, dict[str, Any]] = {}
        for idx, (tool_name, args) in enumerate(calls, start=10):
            status, _, body = _http_request(
                f"{self.base_url}/mcp",
                method="POST",
                headers=headers,
                payload={
                    "jsonrpc": "2.0",
                    "id": idx,
                    "method": "tools/call",
                    "params": {"name": tool_name, "arguments": args},
                },
            )
            self.assertEqual(status, 200, f"Tool {tool_name} failed HTTP")
            res = json.loads(body)["result"]
            self.assertFalse(res["isError"], f"Tool {tool_name} returned error: {res}")
            results_by_tool[tool_name] = res

        guide_img_path = json.loads(results_by_tool["upload_guide_image"]["content"][0]["text"])["path"]
        created_task_id = json.loads(results_by_tool["add_task"]["content"][0]["text"])["id"]
        created_log_id = json.loads(results_by_tool["log_care"]["content"][0]["text"])["id"]

        # Verify 0.1.1 additions via MCP: sort_order, task photo fields, update_care_log, get_photo_image
        extra_calls = [
            ("add_plant", {"id": "mint", "name": "Mint", "zone_id": "balcony", "sort_order": 0}),
            ("update_plant", {"plant_id": "basil", "sort_order": 5}),
            (
                "update_task",
                {
                    "task_id": created_task_id,
                    "thumb": guide_img_path,
                    "full_photo": guide_img_path,
                    "thumb_cap": "Pinch diagram",
                },
            ),
            (
                "update_care_log",
                {
                    "entry_id": created_log_id,
                    "product_dose": "Filtered water 500 ml",
                    "notes": "Morning check",
                },
            ),
        ]
        for idx, (tool_name, args) in enumerate(extra_calls, start=50):
            status, _, body = _http_request(
                f"{self.base_url}/mcp",
                method="POST",
                headers=headers,
                payload={
                    "jsonrpc": "2.0",
                    "id": idx,
                    "method": "tools/call",
                    "params": {"name": tool_name, "arguments": args},
                },
            )
            self.assertEqual(status, 200)
            res = json.loads(body)["result"]
            self.assertFalse(res["isError"], f"Tool {tool_name} returned error: {res}")

        # Verify plant sort_order reordering
        ordered_ids = [p["id"] for p in self.store.list_catalog(zone_id="balcony")["plants"]]
        self.assertEqual(ordered_ids, ["mint", "basil"])

        # Verify get_photo_image (by plant_id thumb/full and by path) + traversal rejection
        for idx, args in enumerate(
            [
                {"plant_id": "basil", "variant": "thumb"},
                {"plant_id": "basil", "variant": "full"},
                {"path": guide_img_path},
            ],
            start=60,
        ):
            status, _, body = _http_request(
                f"{self.base_url}/mcp",
                method="POST",
                headers=headers,
                payload={
                    "jsonrpc": "2.0",
                    "id": idx,
                    "method": "tools/call",
                    "params": {"name": "get_photo_image", "arguments": args},
                },
            )
            self.assertEqual(status, 200)
            res = json.loads(body)["result"]
            self.assertFalse(res["isError"], res)
            self.assertEqual(len(res["content"]), 2)
            self.assertEqual(res["content"][1]["type"], "image")
            self.assertIn(res["content"][1]["mimeType"], ("image/png", "image/jpeg"))
            decoded = base64.b64decode(res["content"][1]["data"])
            self.assertGreater(len(decoded), 0)

        status, _, body = _http_request(
            f"{self.base_url}/mcp",
            method="POST",
            headers=headers,
            payload={
                "jsonrpc": "2.0",
                "id": 65,
                "method": "tools/call",
                "params": {"name": "get_photo_image", "arguments": {"path": "../garden.db"}},
            },
        )
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["result"]["isError"])

        for idx, uri in enumerate(
            [
                "garden://summary",
                "garden://profile",
                "garden://zones",
                "garden://plants",
                "garden://guides",
                "garden://tasks",
                "garden://shopping",
            ],
            start=100,
        ):
            status, _, body = _http_request(
                f"{self.base_url}/mcp",
                method="POST",
                headers=headers,
                payload={
                    "jsonrpc": "2.0",
                    "id": idx,
                    "method": "resources/read",
                    "params": {"uri": uri},
                },
            )
            self.assertEqual(status, 200)
            payload_text = json.loads(body)["result"]["contents"][0]["text"]
            self.assertTrue(json.loads(payload_text))

    def test_mcp_stdio_transport(self) -> None:
        env = dict(os.environ)
        env["GARDEN_DATA_DIR"] = str(self.data_dir)
        messages = [
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "list_zones", "arguments": {}}}),
        ]
        proc = subprocess.run(
            [sys.executable, str(APP_DIR / "mcp_server.py")],
            input="\n".join(messages) + "\n",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
            timeout=10,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = [json.loads(line) for line in proc.stdout.strip().splitlines() if line.strip()]
        self.assertEqual(len(lines), 2)
        zones_payload = json.loads(lines[1]["result"]["content"][0]["text"])
        self.assertEqual(len(zones_payload["zones"]), 4)

    def test_http_mcp_blocks_source_path_and_checks_origin_and_chunked(self) -> None:
        headers = {"Authorization": f"Bearer {self.token}"}
        local_img = self.data_dir / "local.png"
        local_img.write_bytes(VALID_PNG_BYTES)
        self.store.add_plant({"id": "sage", "name": "Sage", "zone_id": "patio"})

        # source_path must be blocked over HTTP MCP
        for idx, (tool_name, args) in enumerate(
            [
                ("add_plant_photo", {"plant_id": "sage", "source_path": str(local_img)}),
                ("add_plant", {"name": "Thyme", "zone_id": "patio", "photo": {"source_path": str(local_img)}}),
                ("upload_guide_image", {"source_path": str(local_img)}),
            ],
            start=200,
        ):
            status, _, body = _http_request(
                f"{self.base_url}/mcp",
                method="POST",
                headers=headers,
                payload={
                    "jsonrpc": "2.0",
                    "id": idx,
                    "method": "tools/call",
                    "params": {"name": tool_name, "arguments": args},
                },
            )
            self.assertEqual(status, 200)
            res = json.loads(body)["result"]
            self.assertTrue(res["isError"], f"{tool_name} unexpectedly allowed source_path over HTTP")

        # DNS rebinding Origin check
        status, _, _ = _http_request(
            f"{self.base_url}/mcp",
            method="POST",
            headers={**headers, "Origin": "https://evil.example"},
            payload={"jsonrpc": "2.0", "id": 210, "method": "tools/list"},
        )
        self.assertEqual(status, 403)

        status, _, _ = _http_request(
            f"{self.base_url}/mcp",
            method="POST",
            headers={**headers, "Origin": f"http://127.0.0.1:{self.port}"},
            payload={"jsonrpc": "2.0", "id": 211, "method": "tools/list"},
        )
        self.assertEqual(status, 200)

        # Chunked Transfer-Encoding on POST /mcp
        rpc_bytes = json.dumps({"jsonrpc": "2.0", "id": 212, "method": "tools/list"}).encode("utf-8")
        split_at = len(rpc_bytes) // 2
        part1, part2 = rpc_bytes[:split_at], rpc_bytes[split_at:]
        chunked_body = (
            f"{len(part1):x}\r\n".encode("ascii") + part1 + b"\r\n"
            + f"{len(part2):x}\r\n".encode("ascii") + part2 + b"\r\n"
            + b"0\r\n\r\n"
        )
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request(
                "POST",
                "/mcp",
                body=chunked_body,
                headers={
                    "Authorization": f"Bearer {self.token}",
                    "Content-Type": "application/json",
                    "Transfer-Encoding": "chunked",
                },
            )
            resp = conn.getresponse()
            raw = resp.read()
            self.assertEqual(resp.status, 200)
            tools = json.loads(raw)["result"]["tools"]
            self.assertEqual(len(tools), len(TOOL_DEFINITIONS))
        finally:
            conn.close()

    def test_static_security_payload_limits_and_concurrent_writes(self) -> None:
        # Path traversal & forbidden extensions
        for path in ("/static/../server.py", "/garden.db", "/static/..%2Fserver.py"):
            status, _, _ = _http_request(f"{self.base_url}{path}")
            self.assertEqual(status, 403, f"Expected 403 for {path}, got {status}")

        # Malformed JSON -> 400
        req = urllib.request.Request(
            f"{self.base_url}/api/tasks",
            data=b"{bad json",
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            urllib.request.urlopen(req, timeout=10)
            self.fail("Expected HTTP 400")
        except urllib.error.HTTPError as err:
            with err:
                self.assertEqual(err.code, 400)

        # Oversized Content-Length -> 413
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.putrequest("POST", "/api/tasks")
            conn.putheader("Content-Type", "application/json")
            conn.putheader("Content-Length", str(3 * 1024 * 1024))
            conn.endheaders()
            resp = conn.getresponse()
            resp.read()
            self.assertEqual(resp.status, 413)
        finally:
            conn.close()

        # Concurrent multi-threaded HTTP task writes
        statuses: list[int] = []
        lock = threading.Lock()

        def _worker(idx: int) -> None:
            st, _, _ = _http_request(
                f"{self.base_url}/api/tasks",
                method="POST",
                payload={"title": f"Concurrent task {idx}", "phase": "now"},
            )
            with lock:
                statuses.append(st)

        threads = [threading.Thread(target=_worker, args=(i,)) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)

        self.assertEqual(statuses, [201] * 8)
        self.assertEqual(len(self.store.list_tasks()["tasks"]), 8)

    def test_remote_auth_boundary_and_trusted_proxy(self) -> None:
        img = self.store.save_guide_image(data_bytes=VALID_PNG_BYTES, filename="auth_check.png")

        # Non-loopback client simulation (trust_loopback=False, no trusted proxy)
        remote_srv = create_server(
            host="127.0.0.1",
            port=0,
            store=self.store,
            mcp_token=self.token,
            trusted_proxies=set(),
            trust_loopback=False,
        )
        remote_port = remote_srv.server_address[1]
        remote_url = f"http://127.0.0.1:{remote_port}"
        remote_thread = threading.Thread(target=remote_srv.serve_forever, daemon=True)
        remote_thread.start()
        try:
            # Watchdog health stays open without auth
            st, _, _ = _http_request(f"{remote_url}/api/health")
            self.assertEqual(st, 200)

            # UI, REST API, and media require Bearer token when non-trusted
            for method, path, payload in (
                ("GET", "/", None),
                ("GET", "/api/summary", None),
                ("GET", f"/{img['path']}", None),
                ("POST", "/api/tasks", {"title": "Unauthorized", "phase": "now"}),
            ):
                st, _, _ = _http_request(f"{remote_url}{path}", method=method, payload=payload)
                self.assertEqual(st, 401, f"Expected 401 for unauthenticated {method} {path}")

            auth_headers = {"Authorization": f"Bearer {self.token}"}
            st, _, _ = _http_request(f"{remote_url}/", headers=auth_headers)
            self.assertEqual(st, 200)
            st, _, _ = _http_request(f"{remote_url}/api/summary", headers=auth_headers)
            self.assertEqual(st, 200)
            st, _, _ = _http_request(f"{remote_url}/{img['path']}", headers=auth_headers)
            self.assertEqual(st, 200)
            st, _, _ = _http_request(
                f"{remote_url}/api/tasks",
                method="POST",
                headers=auth_headers,
                payload={"title": "Authorized", "phase": "now"},
            )
            self.assertEqual(st, 201)
        finally:
            remote_srv.shutdown()
            remote_srv.server_close()
            remote_thread.join(timeout=3)

        # Trusted proxy (e.g. HA Ingress): UI/API allowed, /mcp still requires Bearer token
        proxy_srv = create_server(
            host="127.0.0.1",
            port=0,
            store=self.store,
            mcp_token=self.token,
            trusted_proxies={"127.0.0.1"},
            trust_loopback=False,
        )
        proxy_port = proxy_srv.server_address[1]
        proxy_url = f"http://127.0.0.1:{proxy_port}"
        proxy_thread = threading.Thread(target=proxy_srv.serve_forever, daemon=True)
        proxy_thread.start()
        try:
            st, _, _ = _http_request(f"{proxy_url}/")
            self.assertEqual(st, 200)
            st, _, _ = _http_request(f"{proxy_url}/api/summary")
            self.assertEqual(st, 200)
            st, _, _ = _http_request(
                f"{proxy_url}/mcp",
                method="POST",
                payload={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            )
            self.assertEqual(st, 401)
        finally:
            proxy_srv.shutdown()
            proxy_srv.server_close()
            proxy_thread.join(timeout=3)


class IngressAndSanitizationTests(unittest.TestCase):
    def test_html_and_js_use_ingress_relative_urls(self) -> None:
        for html_file in APP_DIR.glob("*.html"):
            text = html_file.read_text(encoding="utf-8")
            self.assertNotIn('href="/', text, f"Root-anchored href in {html_file.name}")
            self.assertNotIn('src="/', text, f"Root-anchored src in {html_file.name}")

        app_js = (APP_DIR / "static" / "app.js").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"""api\(['"]/""", app_js), "Root-anchored api('/...') found in app.js")

    def test_ha_frigate_ui_chrome_and_theme_hooks(self) -> None:
        for html_name in ("index.html", "tasks.html", "shopping.html", "guides.html", "catalog.html"):
            content = (APP_DIR / html_name).read_text(encoding="utf-8")
            self.assertIn("garden-theme", content, f"{html_name} missing no-flash theme script")
            self.assertIn("app-topbar", content, f"{html_name} missing compact app-topbar")
            self.assertIn("static/styles.css", content, f"{html_name} missing static/styles.css")
            self.assertIn("data-theme-toggle", content, f"{html_name} missing mobile theme toggle")

        index_html = (APP_DIR / "index.html").read_text(encoding="utf-8")
        self.assertNotIn('<header class="hero">', index_html)

        app_js = (APP_DIR / "static" / "app.js").read_text(encoding="utf-8")
        for token in ("app-rail", "mobile-bottom-bar", "garden-theme", "data-theme-toggle"):
            self.assertIn(token, app_js)

        styles_css = (APP_DIR / "static" / "styles.css").read_text(encoding="utf-8")
        self.assertIn(':root[data-theme="dark"]', styles_css)
        self.assertIn("#22c55e", styles_css)
        self.assertIn("#16a34a", styles_css)
        self.assertNotIn("Iowan Old Style", styles_css)

    def test_frontend_hides_technical_storage_details(self) -> None:
        frontend_files = (
            "index.html",
            "tasks.html",
            "shopping.html",
            "guides.html",
            "catalog.html",
            "static/app.js",
        )
        forbidden = (
            "sqlite",
            "garden.db",
            "server.py",
            "start.command",
            "127.0.0.1",
            "rail-db-status",
            "full-res",
            "via mcp",
            "mcp tool",
            "mcp assistant",
            "rest api",
            "update_garden_profile",
            "upsert_guide",
            "upload_guide_image",
            "add_zone",
            "add_plant",
        )
        violations: list[str] = []
        for rel in frontend_files:
            content = (APP_DIR / rel).read_text(encoding="utf-8")
            for idx, line in enumerate(content.splitlines(), start=1):
                low = line.lower()
                for term in forbidden:
                    if term in low:
                        violations.append(f"{rel}:{idx}: found {term!r} in {line.strip()}")

        self.assertEqual(
            violations,
            [],
            "Found technical details exposed in frontend UI:\n" + "\n".join(violations),
        )

        styles_css = (APP_DIR / "static" / "styles.css").read_text(encoding="utf-8")
        self.assertNotIn(".rail-db-status", styles_css)
        self.assertNotIn(".db-dot", styles_css)

        # No hardcoded Russian shopping categories, guide steps formatted in both branches, noopener on _blank
        app_js = (APP_DIR / "static" / "app.js").read_text(encoding="utf-8")
        for ru_term in ("Защита растений", "Шпалера", "Почва", "Прочее"):
            self.assertNotIn(ru_term, app_js)
        self.assertGreaterEqual(app_js.count("escGuideStep(s)"), 3)
        for match in re.finditer(r"<a\b[^>]*target=[\"']_blank[\"'][^>]*>", app_js):
            self.assertIn("noopener", match.group(0), f"Missing rel=noopener on {match.group(0)}")

    def test_no_personal_seed_strings_in_addon_package(self) -> None:
        this_file = Path(__file__).resolve()
        forbidden = re.compile(r"jrvezh|armenia|yerevan|kotayk|джрвеж|ջրվեժ", re.IGNORECASE)
        for path in HA_ADDON_DIR.rglob("*"):
            if not path.is_file() or path.resolve() == this_file:
                continue
            if "__pycache__" in path.parts or path.suffix.lower() in (".png", ".jpg", ".pyc"):
                continue
            content = path.read_text(encoding="utf-8")
            self.assertIsNone(
                forbidden.search(content),
                f"Personal reference found in {path.relative_to(HA_ADDON_DIR)}",
            )


if __name__ == "__main__":
    unittest.main()
