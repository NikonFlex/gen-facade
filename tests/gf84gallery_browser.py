"""Playwright E2E verification for GF8.4 gallery (desktop + mobile + Studio 3.7)."""

import functools
import http.server
import json
import sys
import threading
import urllib.parse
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


def trial_rank(house: dict, idx: int):
    trials = house.get("trials") or []
    if idx < 0 or idx >= len(trials):
        return (-1e9, -1e9, 1e9, -idx)
    t = trials[idx]
    if not t.get("ok"):
        return (-1e9, -1e9, 1e9, -idx)
    s_val = float(t["s"]) if t.get("s") is not None else -1e9
    a_val = float(t["a"]) if t.get("a") is not None else -1e9
    f_len = len(t.get("fields") or [])
    return (s_val, a_val, -f_len, -idx)


def beats_mode(house: dict, better: str, base: str) -> bool:
    picks = house.get("picks") or {}
    return trial_rank(house, picks.get(better, 0)) > trial_rank(house, picks.get(base, 0))


def pick_targets(houses: list[dict], has_turn: bool = False) -> list[tuple[str, str]]:
    by_id = {h["id"]: h for h in houses}
    targets: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def add(hid: str, mode: str):
        if hid in by_id and (hid, mode) not in seen:
            seen.add((hid, mode))
            targets.append((hid, mode))

    pairs = [("vent", "rise"), ("rise", "prior"), ("tint", "vent")]
    if has_turn:
        pairs.append(("turn", "tint"))
    for better, base in pairs:
        win = next((h for h in houses if beats_mode(h, better, base)), None)
        if win:
            add(win["id"], better)

    for hid, mode in (
        ("481-h05", "tint"),
        ("471-h01", "vent"),
        ("471-h03", "vent"),
        ("471-h39", "rise"),
    ):
        add(hid, mode)

    return targets


def check_studio_href(href: str, expected_house: dict | None = None, mode: str | None = None):
    assert href and href.startswith("studio/index.html#gf25="), f"Bad studio href: {href}"
    encoded = href.split("#gf25=", 1)[1]
    project = json.loads(urllib.parse.unquote(encoded))
    assert isinstance(project, dict) and "input" in project, "Decoded project missing input"
    if expected_house and mode:
        idx = (expected_house.get("picks") or {}).get(mode, 0)
        trial = (expected_house.get("trials") or [{}])[idx]
        fields = set(trial.get("fields") or [])
        inp = project["input"]
        if "input.gf84Vent" in fields:
            assert "gf84Vent" in inp, f"Missing input.gf84Vent for {expected_house['id']}/{mode}"
        if "input.gf84Tint" in fields:
            assert "gf84Tint" in inp, f"Missing input.gf84Tint for {expected_house['id']}/{mode}"
        if "input.gf84Slope" in fields:
            assert inp.get("gf84Slope") in {"rear", "left", "right"}, (
                f"Invalid input.gf84Slope for {expected_house['id']}/{mode}: {inp.get('gf84Slope')}"
            )


def switch_hash(page, target_hash: str, timeout_ms: int = 90000):
    page.evaluate("h => { location.hash = h; }", target_hash)
    page.wait_for_function(
        "h => document.getElementById('hashLink')?.textContent?.trim() === h",
        arg=target_hash,
        timeout=timeout_ms,
    )
    wait_viewports_ready(page, timeout_ms)


def verify_gallery(site_dir: Path, eyes_dir: Path):
    data_path = site_dir / "data.json"
    if not data_path.exists():
        print(f"SKIP: data.json not found in {site_dir}")
        return
    data = json.loads(data_path.read_text(encoding="utf-8"))
    houses = data["houses"]
    assert houses, "data.json has no houses"
    by_id = {h["id"]: h for h in houses}
    eyes_dir.mkdir(parents=True, exist_ok=True)

    server, base_url = start_server(site_dir)
    errors: list[str] = []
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

            has_turn = bool((data.get("summary") or {}).get("turn"))
            expected_methods = 5 if has_turn else 4
            assert page.locator("#methodBar .seg-btn").count() == expected_methods
            assert page.locator("#trialsBody tr").count() >= 1
            assert not page.locator("#agentsPanel").is_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

            # Check method switching keeps active house
            active_before = page.locator("#houseList .house-item.active").get_attribute(
                "data-house-id"
            )
            page.locator("#methodBar .seg-btn[data-method='tint']").click()
            wait_viewports_ready(page, 90000)
            active_after = page.locator("#houseList .house-item.active").get_attribute(
                "data-house-id"
            )
            assert active_before == active_after

            # Capture viewport-pair screenshots for winners and explicit targets
            targets = pick_targets(houses, has_turn=has_turn)
            for hid, mode in targets:
                target_hash = f"#{hid}/{mode}"
                switch_hash(page, target_hash, 90000)
                assert page.evaluate("location.hash") == target_hash
                href = page.locator("#afterStudio").get_attribute("href")
                check_studio_href(href, by_id[hid], mode)
                page.locator(".viewport-pair").screenshot(path=str(eyes_dir / f"{hid}-{mode}.png"))
                if hid == "471-h03" and mode == "vent":
                    page.locator("#side-garden").click()
                    wait_viewports_ready(page, 90000)
                    page.locator(".viewport-pair").screenshot(
                        path=str(eyes_dir / "471-h03-vent-garden.png")
                    )
                    page.locator("#side-street").click()
                    wait_viewports_ready(page, 90000)

            # Click a trial row in history
            if page.locator("#trialsBody tr").count() >= 2:
                page.locator("#trialsBody tr").nth(1).click()
                wait_viewports_ready(page, 90000)

            # Mobile layout check (390px)
            first_hid, first_mode = targets[0] if targets else (houses[0]["id"], "vent")
            mobile = browser.new_page(viewport={"width": 390, "height": 844})
            mobile.on("pageerror", lambda err: errors.append(f"mobile pageerror: {err}"))
            mobile.goto(
                f"{base_url}/index.html#{first_hid}/{first_mode}",
                wait_until="domcontentloaded",
                timeout=90000,
            )
            wait_viewports_ready(mobile, 90000)
            assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            mobile.close()

            # Native Studio 3.7 handoff check
            studio_href = page.locator("#afterStudio").get_attribute("href")
            check_studio_href(studio_href)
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
    print(f"GF8.4 PLAYWRIGHT OK ({len(houses)} houses, {len(targets)} shots).")


if __name__ == "__main__":
    site = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("outputs/gf84/web")
    eyes = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("outputs/gf84/eyes")
    if not site.exists():
        print(f"SKIP: site directory not found: {site}")
        sys.exit(0)
    verify_gallery(site, eyes)
