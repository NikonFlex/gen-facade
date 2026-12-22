"""Playwright E2E verification for GF8.3 gallery (desktop + mobile + Studio 3.7)."""

import functools
import http.server
import json
import sys
import threading
from pathlib import Path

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


def wait_viewports_ready(page, timeout_ms: int = 90000):
    js = """() => {
        const stages = [...document.querySelectorAll('.vp-stage')];
        return stages.length === 2 && stages.every((s) => s.dataset.ready === 'true');
    }"""
    page.wait_for_function(js, timeout=timeout_ms)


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

            page.goto(f"{base_url}/index.html", wait_until="domcontentloaded", timeout=90000)
            page.wait_for_selector("#houseList .house-item", timeout=90000)
            wait_viewports_ready(page, 90000)

            assert page.locator("#methodBar .seg-btn").count() == 4
            assert page.locator("#trialsBody tr").count() >= 1
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

            if screenshot_path:
                page.screenshot(path=str(screenshot_path), full_page=True)

            # Deep-link hash check (#id/flow)
            first_h = houses[0]
            target_hash = f"#{first_h['id']}/flow"
            page.evaluate(f"location.hash = '{target_hash}'")
            wait_viewports_ready(page, 90000)
            assert page.evaluate("location.hash") == target_hash

            # Agent panel check when present in data.json
            agent_house = next((h for h in houses if h.get("agents")), None)
            if agent_house:
                agent_hash = f"#{agent_house['id']}/team"
                page.evaluate(f"location.hash = '{agent_hash}'")
                wait_viewports_ready(page, 90000)
                assert page.locator("#agentsPanel").is_visible()
                assert page.locator("#agentSteps .agent-step").count() >= 1

            # Click a trial row in history
            if page.locator("#trialsBody tr").count() >= 2:
                page.locator("#trialsBody tr").nth(1).click()
                wait_viewports_ready(page, 90000)

            # Mobile layout check (390px)
            mobile = browser.new_page(viewport={"width": 390, "height": 844})
            mobile.on("pageerror", lambda err: errors.append(f"mobile pageerror: {err}"))
            mobile.goto(
                f"{base_url}/index.html{target_hash}",
                wait_until="domcontentloaded",
                timeout=90000,
            )
            wait_viewports_ready(mobile, 90000)
            assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            mobile.close()

            # Native Studio 3.7 handoff check
            studio_href = page.locator("#afterStudio").get_attribute("href")
            assert studio_href and studio_href.startswith("studio/index.html#gf25=")
            studio_page = browser.new_page(viewport={"width": 1280, "height": 840})
            studio_page.on("pageerror", lambda err: errors.append(f"studio pageerror: {err}"))
            studio_page.goto(
                f"{base_url}/{studio_href}",
                wait_until="domcontentloaded",
                timeout=90000,
            )
            studio_page.wait_for_selector("#stage canvas", timeout=90000)
            studio_page.close()

            page.close()
            browser.close()
    finally:
        server.server_close()

    assert not errors, f"Browser errors detected: {errors}"
    print(f"GF8.3 PLAYWRIGHT OK ({len(houses)} houses).")


if __name__ == "__main__":
    site = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("outputs/gf83/web")
    shot = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("outputs/gf83/shot.png")
    if not site.exists():
        print(f"SKIP: site directory not found: {site}")
        sys.exit(0)
    verify_gallery(site, shot)
