"""Playwright E2E verification for gf#861 v0.3 gallery (/v3/).

Verifies HTTP and unpacked GF861-v3.zip (file://) on desktop (1440x900) and
mobile (390x844): 4 KPIs, 5 v3 methods (a/b/c/full/oracle), ablation view,
3x3 niche grid, intent[7], graph tables, synchronized walls, real Studio 3.7
3D canvas, online links ../v2/ and ../pitch/ (stripped in ZIP), and zero
horizontal overflow/errors/external requests.

Usage:
    /usr/bin/python3 tests/gf861_v3_live.py outputs/gf861-v3/ui-mock/gallery [--shots <dir>]
"""

from __future__ import annotations

import functools
import http.server
import os
import sys
import tempfile
import threading
import urllib.parse
import zipfile
from pathlib import Path

from playwright.sync_api import Page, sync_playwright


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


def attach_guards(
    page: Page,
    console_errors: list[str],
    page_errors: list[str],
    net_blocked: list[str],
) -> None:
    allowed = ("http://127.0.0.1", "http://localhost", "file://", "data:", "blob:")

    def on_route(route):
        url = route.request.url
        if url.startswith(allowed):
            route.continue_()
        else:
            net_blocked.append(url)
            route.abort()

    page.route("**/*", on_route)
    page.on(
        "console",
        lambda msg: console_errors.append(msg.text) if msg.type == "error" else None,
    )
    page.on("pageerror", lambda err: page_errors.append(str(err)))


def assert_no_overflow(page: Page, label: str) -> None:
    metrics = page.evaluate(
        "() => ({sw: document.documentElement.scrollWidth, "
        "cw: document.documentElement.clientWidth})"
    )
    assert metrics["sw"] <= metrics["cw"] + 2, f"Overflow on {label}: {metrics}"


def wait_ready(page: Page) -> None:
    page.wait_for_selector("main[data-load-state='ready']", timeout=15000)


def verify_studio_3d(page: Page, base_url: str, label: str, shots_dir: Path | None) -> None:
    link = page.locator("a.studio-link").first
    if link.count() == 0:
        page.locator("[data-subset='valid']").click()
        link = page.locator("a.studio-link").first
    href = link.get_attribute("href")
    assert href and href.startswith("studio/index.html#gf25="), f"{label}: bad 3D href {href}"
    target = urllib.parse.urljoin(base_url, href)
    sp = page.context.new_page()
    errs: list[str] = []
    sp.on("pageerror", lambda e: errs.append(str(e)))
    sp.goto(target, wait_until="domcontentloaded", timeout=60000)
    sp.wait_for_selector("#stage canvas, canvas", timeout=90000)
    sp.wait_for_timeout(1200)
    assert sp.locator("canvas").count() >= 1, f"{label}: Studio canvas missing"
    assert not errs, f"{label}: Studio page errors: {errs}"
    if shots_dir and label == "http-desktop":
        sp.screenshot(path=str(shots_dir / "v3-studio-3d.png"))
    sp.close()


def verify_mode(
    page: Page,
    base_url: str,
    label: str,
    *,
    is_zip: bool,
    check_3d: bool,
    shots_dir: Path | None,
) -> None:
    console_errors: list[str] = []
    page_errors: list[str] = []
    net_blocked: list[str] = []
    attach_guards(page, console_errors, page_errors, net_blocked)

    page.goto(base_url, wait_until="domcontentloaded", timeout=30000)
    wait_ready(page)
    assert not page.locator("#error-box").is_visible(), f"{label}: error-box visible"
    assert_no_overflow(page, f"{label}:initial")

    # Online links present over HTTP, stripped inside offline ZIP
    if is_zip:
        assert page.locator("#v2-switch-link").count() == 0
        assert page.locator("#pitch-switch-link").count() == 0
        assert page.locator("#download-zip").count() == 0
    else:
        assert page.locator("#v2-switch-link").get_attribute("href") == "../v2/"
        assert page.locator("#pitch-switch-link").get_attribute("href") == "../pitch/"

    # 5 v3 methods present
    assert page.locator("[data-method-btn]").count() == 5
    # 4 KPI cards present
    assert page.locator(".kpi-card").count() == 4
    if page.locator("#kpi-valid-sub").inner_text().startswith("FULL · 431"):
        assert "99,8%" in page.locator("#kpi-valid").inner_text()
        image = page.locator("#concepts-grid img").first
        image.wait_for(state="visible")
        assert image.evaluate("el => el.getBoundingClientRect().bottom <= innerHeight")
    # Lazy house script loaded
    assert page.locator("script[data-house-script]").count() >= 1

    if shots_dir:
        page.screenshot(path=str(shots_dir / f"{label}-facades.png"), full_page=True)

    # Ablation tab
    page.locator("[data-view-mode='ablation']").click()
    page.wait_for_selector("#ablation-view:not([hidden])")
    assert page.locator(".ablation-card").count() == 5
    assert page.locator("#ablation-summary-body tr").count() == 5
    if page.locator("#kpi-valid-sub").inner_text().startswith("FULL · 431"):
        delta = page.locator("#ablation-deltas-grid").inner_text()
        assert "Full − B" in delta and "−33,3" in delta
        assert "Full − B_rand" in delta and "−16,7" in delta
        assert "2/12" in page.locator("#ablation-summary-body").inner_text()
    assert_no_overflow(page, f"{label}:ablation")
    if shots_dir and label == "http-desktop":
        page.screenshot(path=str(shots_dir / f"{label}-ablation.png"), full_page=True)

    # Rounds & 3x3 niche map & intent[7]
    page.locator("[data-view-mode='rounds']").click()
    page.wait_for_selector("#rounds-view:not([hidden])")
    assert page.locator(".niche-cell").count() == 9
    assert page.locator("#intent-strip .pill").count() == 7
    assert_no_overflow(page, f"{label}:rounds")
    if shots_dir and label == "http-desktop":
        page.screenshot(path=str(shots_dir / f"{label}-rounds.png"), full_page=True)

    # Compare tab with synchronized walls
    page.locator("[data-view-mode='compare']").click()
    page.wait_for_selector("#compare-view:not([hidden])")
    page.locator("#wall-tabs [data-wall-btn='0']").click()
    assert_no_overflow(page, f"{label}:compare")

    # Graph tab
    page.locator("[data-view-mode='graph']").click()
    page.wait_for_selector("#graph-view:not([hidden])")
    assert page.locator("#graph-container table tbody tr").count() >= 1
    assert_no_overflow(page, f"{label}:graph")

    # Back to facades for 3D check
    page.locator("[data-view-mode='portfolio']").click()
    page.wait_for_selector("#portfolio-view:not([hidden])")
    if check_3d:
        verify_studio_3d(page, base_url, label, shots_dir)

    assert not net_blocked, f"{label}: external network blocked: {net_blocked}"
    assert not page_errors, f"{label}: page errors: {page_errors}"
    assert not console_errors, f"{label}: console errors: {console_errors}"


def verify_direct(page: Page, http_url: str):
    url = f"{http_url}/?house=q02&brief=private&method=c&view=rounds"
    page.goto(url)
    wait_ready(page)
    assert page.locator("#house-select").input_value() == "q02"
    assert page.locator("[data-method-btn=c]").get_attribute("aria-pressed") == "true"
    assert page.locator("[data-brief-btn=private]").get_attribute("aria-pressed") == "true"
    assert page.locator("#rounds-view").is_visible()
    assert "Приватность" in page.locator("#intent-strip").inner_text()
    assert page.locator("#v2-comparison-body tbody tr").count() == 9
    page.locator("[data-view-mode=ablation]").click()
    assert "Oracle" in page.locator("#ablation-summary-body").inner_text()


def run_all(gallery_dir: Path, shots_dir: Path | None) -> None:
    zip_path = gallery_dir / "GF861-v3.zip"
    assert zip_path.is_file(), f"Missing {zip_path}"
    server, http_url = start_server(gallery_dir)
    http_url = os.environ.get("GF861_LIVE_URL", http_url).rstrip("/")
    desk = {"width": 1440, "height": 900}
    mob = {"width": 390, "height": 844}
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                args=[
                    "--use-gl=angle",
                    "--use-angle=swiftshader-webgl",
                    "--enable-unsafe-swiftshader",
                    "--ignore-gpu-blocklist",
                ]
            )
            c1 = browser.new_context(viewport=desk)
            verify_mode(
                c1.new_page(),
                f"{http_url}/index.html",
                "http-desktop",
                is_zip=False,
                check_3d=True,
                shots_dir=shots_dir,
            )
            verify_direct(c1.new_page(), http_url)
            c1.close()

            c2 = browser.new_context(viewport=mob, is_mobile=True, has_touch=True)
            verify_mode(
                c2.new_page(),
                f"{http_url}/index.html",
                "http-mobile",
                is_zip=False,
                check_3d=False,
                shots_dir=shots_dir,
            )
            c2.close()

            with tempfile.TemporaryDirectory(prefix="gf861-v3-zip-") as tmp:
                with zipfile.ZipFile(zip_path) as zf:
                    zf.extractall(tmp)
                file_url = (Path(tmp) / "index.html").as_uri()
                c3 = browser.new_context(viewport=desk)
                verify_mode(
                    c3.new_page(),
                    file_url,
                    "file-zip-desktop",
                    is_zip=True,
                    check_3d=True,
                    shots_dir=None,
                )
                c3.close()
            c4 = browser.new_context(viewport=mob, is_mobile=True, has_touch=True)
            with tempfile.TemporaryDirectory(prefix="gf861-v3-mob-") as temp_dir:
                with zipfile.ZipFile(zip_path) as zf:
                    zf.extractall(temp_dir)
                mobile_path = (Path(temp_dir) / "index.html").as_uri()
                verify_mode(
                    c4.new_page(),
                    mobile_path,
                    "file-zip-mobile",
                    is_zip=True,
                    check_3d=False,
                    shots_dir=None,
                )
            c4.close()
            browser.close()
    finally:
        server.shutdown()


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(
            "Usage: /usr/bin/python3 tests/gf861_v3_live.py <gallery_dir> [--shots <dir>]",
            file=sys.stderr,
        )
        return 2
    gallery_dir = Path(argv[1]).resolve()
    shots_dir: Path | None = None
    if "--shots" in argv:
        i = argv.index("--shots")
        if i + 1 < len(argv):
            shots_dir = Path(argv[i + 1]).resolve()
            shots_dir.mkdir(parents=True, exist_ok=True)
    run_all(gallery_dir, shots_dir)
    print("gf861_v3_live PASS: http-desktop, http-mobile, file-zip-desktop/mobile + Studio 3.7 3D")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
