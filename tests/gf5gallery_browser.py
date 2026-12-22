"""Universal Playwright E2E verification for GF5 gallery (mock and real outputs/site)."""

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


def wait_all_viewports_ready(page, expected_count: int):
    page.wait_for_function(
        f"""() => {{
            const stages = [...document.querySelectorAll('.vp-card:not([hidden]) .vp-stage')];
            const ok = stages.every((s) => s.dataset.ready === 'true');
            return stages.length === {expected_count} && ok;
        }}""",
        timeout=30000,
    )


def wait_house_title(page, house_id: str):
    js = "(id) => document.querySelector('#activeHouseTitle')?.textContent?.includes(id)"
    page.wait_for_function(js, arg=house_id, timeout=10000)


def verify_active_badges(page, manifest: dict):
    raw_hash = page.evaluate("location.hash").lstrip("#")
    assert "/" in raw_hash, f"Expected #houseId/goal hash, got {raw_hash!r}"
    house_id, goal = raw_hash.split("/", 1)
    house_id = unquote(house_id)
    houses_by_id = {h["id"]: h for h in manifest["houses"]}
    assert house_id in houses_by_id, f"Hash house {house_id} not in manifest"

    house = houses_by_id[house_id]
    net_id = manifest["network"]
    prog_id = manifest["strongestProgrammatic"]
    net = house["goals"][goal].get(net_id, {"action": 0, "score": 0, "attempts": []})
    prog = house["goals"][goal].get(prog_id, {"action": 0, "score": 0, "attempts": []})
    diff = net["score"] - prog["score"]

    net_badge = page.locator("#card-network .vp-badge").inner_text()
    cmp_badge = page.locator("#card-compare .vp-badge").inner_text()
    if diff > 1e-6:
        assert "Выиграла" in net_badge
        assert "Уступает" in cmp_badge
    elif diff < -1e-6:
        assert "Уступает" in net_badge
        assert "Выиграл" in cmp_badge
    else:
        assert any(w in net_badge for w in ("Равный результат", "Оставлен исходник"))

    if net.get("attempts"):
        assert page.locator("#card-network .att-chip").count() >= 1
    return house_id, goal


def verify_gallery(site_dir: Path, screenshot_path: Path | None = None):
    manifest = json.loads((site_dir / "data/manifest.json").read_text(encoding="utf-8"))
    houses = manifest["houses"]
    assert houses, "manifest.json has no houses"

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
            wait_all_viewports_ready(page, 3)

            assert page.locator(".summary-details").get_attribute("open") is None
            body_text = page.locator("body").inner_text().lower()
            assert "оракул" not in body_text
            assert "из rows" not in body_text

            first_id, _ = verify_active_badges(page, manifest)
            assert page.locator("#windowDiffGrid .diff-svg").count() >= 1
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

            if screenshot_path:
                page.screenshot(path=str(screenshot_path), full_page=True)

            # Camera side switch (street -> garden -> drag)
            page.locator("#side-garden").click()
            assert "active" in (page.locator("#side-garden").get_attribute("class") or "")
            assert page.locator("#windowDiffGrid .diff-svg").count() >= 1

            drag_box = page.locator("#card-network .vp-drag").bounding_box()
            assert drag_box is not None
            cx = drag_box["x"] + drag_box["width"] / 2
            cy = drag_box["y"] + drag_box["height"] / 2
            page.mouse.move(cx, cy)
            page.mouse.down()
            page.mouse.move(cx + 70, cy - 15)
            page.mouse.up()

            # Framing toggle (house -> plot) and synced zoom
            page.locator("#frame-plot").click()
            wait_all_viewports_ready(page, 3)
            page.locator("#zoomIn").click()
            assert page.locator("#zoomLabel").inner_text() == "125%"
            wait_all_viewports_ready(page, 3)

            # Deep-link hash navigation to another house + light goal
            alt_house = next((h for h in houses if h["id"] != first_id), houses[0])
            alt_id = alt_house["id"]
            page.evaluate(f"location.hash = '#{alt_id}/light'")
            wait_house_title(page, alt_id)
            wait_all_viewports_ready(page, 3)
            assert "active" in (
                page.locator("#goalBar button[data-goal='light']").get_attribute("class") or ""
            )

            # Separate refusals section check on a house with refusals (if present in manifest)
            ref_house = next((h for h in houses if h.get("refusalCount", 0) > 0), None)
            if ref_house is not None:
                ref_id = ref_house["id"]
                page.evaluate(f"location.hash = '#{ref_id}/balance'")
                wait_house_title(page, ref_id)
                ref_details = page.locator(".refusals-box")
                if ref_details.get_attribute("open") is None:
                    ref_details.locator("summary").click()
                assert (
                    page.locator("#refusalBody tr.trial-refused").count()
                    == ref_house["refusalCount"]
                )

            # Mobile phone layout check (390px, no horizontal overflow)
            mobile = browser.new_page(viewport={"width": 390, "height": 844})
            mobile.on("pageerror", lambda err: errors.append(f"mobile pageerror: {err}"))
            mobile_url = f"{base_url}/index.html#{first_id}/balance"
            mobile.goto(mobile_url, wait_until="domcontentloaded")
            wait_all_viewports_ready(mobile, 3)
            assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            mobile.close()

            # Native Studio 3.7 handoff check
            studio_href = page.locator("#card-network .vp-studio-link").get_attribute("href")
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
    print(f"PLAYWRIGHT OK ({len(houses)} houses): desktop+mobile 3D, zoom, diff SVG, Studio 3.7.")


if __name__ == "__main__":
    site = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("outputs/ui-test/site")
    shot = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("outputs/ui-test/screenshot.png")
    if not site.exists():
        print(f"SKIP: site directory not found: {site}")
        sys.exit(0)
    verify_gallery(site, shot)
