"""Universal Playwright E2E verification for GF6 gallery (mock and real outputs/gf6/web)."""

import functools
import http.server
import json
import sys
import threading
from pathlib import Path
from urllib.parse import unquote

from playwright.sync_api import sync_playwright


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        return


def start_server(site_dir: Path):
    handler = functools.partial(QuietHandler, directory=str(site_dir))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}"


def wait_viewports_ready(page):
    js = """() => {
        const stages = [...document.querySelectorAll('.vp-stage')];
        return stages.length === 2 && stages.every((s) => s.dataset.ready === 'true');
    }"""
    page.wait_for_function(js, timeout=30000)


def verify_gallery(site_dir: Path, screenshot_path: Path | None = None):
    data_path = site_dir / "data.json"
    if not data_path.exists():
        print(f"SKIP: data.json not found in {site_dir}")
        return
    data = json.loads(data_path.read_text(encoding="utf-8"))
    houses = data["houses"]
    assert houses, "data.json has no houses"

    server, base_url = start_server(site_dir)
    errors = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=True,
                args=[
                    "--use-gl=angle",
                    "--use-angle=swiftshader",
                    "--enable-webgl",
                    "--ignore-gpu-blocklist",
                ],
            )
            page = browser.new_page(viewport={"width": 1440, "height": 980})
            page.on("pageerror", lambda err: errors.append(f"pageerror: {err}"))
            page.on(
                "console",
                lambda msg: errors.append(f"console.error: {msg.text}")
                if msg.type == "error"
                else None,
            )

            page.goto(f"{base_url}/index.html", wait_until="domcontentloaded")
            page.wait_for_selector("#houseList .house-item")
            wait_viewports_ready(page)

            # Summary collapsed by default, hash has #<id>/<method>/<step>
            assert page.locator(".summary-details").get_attribute("open") is None
            raw_hash = page.evaluate("location.hash").lstrip("#")
            parts = raw_hash.split("/")
            assert len(parts) == 3, f"Expected #id/method/step hash, got {raw_hash!r}"
            first_id = unquote(parts[0])
            assert any(h["id"] == first_id for h in houses)

            # Trajectory SVG & comparison table rendered
            assert page.locator("#trajectoryBox .traj-svg").count() == 1
            assert page.locator("#compareBody tr").count() >= len(data["methods"])
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

            if screenshot_path:
                page.screenshot(path=str(screenshot_path), full_page=True)

            # Click step 1 & step 2 (inspecting decisions and refusal revert if present)
            step_btns = page.locator("#stepStrip .step-btn")
            assert step_btns.count() >= 2
            step_btns.nth(1).click()
            wait_viewports_ready(page)
            assert page.evaluate("location.hash").endswith("/1")
            assert len(page.locator("#decisionCard").inner_text().strip()) > 10

            # Camera side switch (street -> garden -> drag) + framing (house -> plot) + zoom
            page.locator("#side-garden").click()
            assert "active" in (page.locator("#side-garden").get_attribute("class") or "")
            drag_box = page.locator("#card-after .vp-drag").bounding_box()
            assert drag_box is not None
            cx = drag_box["x"] + drag_box["width"] / 2
            cy = drag_box["y"] + drag_box["height"] / 2
            page.mouse.move(cx, cy)
            page.mouse.down()
            page.mouse.move(cx + 60, cy - 15)
            page.mouse.up()

            page.locator("#frame-plot").click()
            wait_viewports_ready(page)
            page.locator("#zoomIn").click()
            assert page.locator("#zoomLabel").inner_text() == "125%"
            wait_viewports_ready(page)

            # Hash deep-link to alternative method & step (e.g. #<id>/rules/2)
            alt_method = next(
                (m["id"] for m in data["methods"] if m["id"] != parts[1]),
                data["methods"][0]["id"],
            )
            alt_house = next((h for h in houses if h["id"] != first_id), houses[0])
            alt_steps = len(alt_house["runs"].get(alt_method, []))
            target_step = min(2, alt_steps)
            target_hash = f"#{alt_house['id']}/{alt_method}/{target_step}"
            page.evaluate(f"location.hash = '{target_hash}'")
            page.wait_for_function(
                "(m) => document.querySelector('#methodBar .seg-btn.active')?.dataset.method === m",
                arg=alt_method,
                timeout=10000,
            )
            wait_viewports_ready(page)

            # Mobile phone layout check (390px, no horizontal overflow)
            mobile = browser.new_page(viewport={"width": 390, "height": 844})
            mobile.on("pageerror", lambda err: errors.append(f"mobile pageerror: {err}"))
            mobile.goto(f"{base_url}/index.html{target_hash}", wait_until="domcontentloaded")
            wait_viewports_ready(mobile)
            assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            mobile.close()

            # Native Studio 3.7 handoff check
            studio_href = page.locator("#afterStudio").get_attribute("href")
            assert studio_href and studio_href.startswith("studio/index.html#gf25=")
            studio_page = browser.new_page(viewport={"width": 1280, "height": 840})
            studio_page.on("pageerror", lambda err: errors.append(f"studio pageerror: {err}"))
            studio_page.goto(f"{base_url}/{studio_href}", wait_until="domcontentloaded")
            studio_page.wait_for_selector("#stage canvas", timeout=20000)
            studio_page.close()

            page.close()
            browser.close()
    finally:
        server.server_close()

    assert not errors, f"Browser errors detected: {errors}"
    print(f"GF6 PLAYWRIGHT OK ({len(houses)} houses): 2x3D, steps, trajectory, hash, Studio 3.7.")


if __name__ == "__main__":
    site = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("outputs/gf6-ui")
    shot = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("outputs/gf6-ui/screenshot.png")
    if not site.exists():
        print(f"SKIP: site directory not found: {site}")
        sys.exit(0)
    verify_gallery(site, shot)
