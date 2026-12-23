"""Playwright E2E check for the gf#861 portfolio gallery.

Covers HTTP and unpacked GF861.zip (file://) on desktop (1440x900) and
mobile (390x844), verifying lazy loading, synchronized walls, brief/method
switchers, honest empty-portfolio & failure views, filters, SVG plan sync,
and opening the real local Studio 3.7 3D scene via studio/index.html#gf25=.

Usage:
    python3 tests/gf861_browser.py outputs/gf861-ui/gallery [--shots <dir>]
"""

from __future__ import annotations

import functools
import http.server
import json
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
    assert metrics["sw"] <= metrics["cw"] + 2, f"Horizontal overflow on {label}: {metrics}"


def wait_house_ready(page: Page) -> None:
    page.wait_for_selector("main[data-load-state='ready']", timeout=15000)


def check_studio_href(href: str | None) -> dict:
    assert href and href.startswith("studio/index.html#gf25="), f"Unexpected 3D href: {href}"
    encoded = href.split("#gf25=", 1)[1]
    project = json.loads(urllib.parse.unquote(encoded))
    assert "input" in project and "yard" in project, "3D snapshot missing input or yard"
    assert isinstance(project["input"].get("fixed"), list), "3D snapshot missing fixed openings"
    return project


def verify_studio_3d(page: Page, base_url: str, mode_label: str, shots_dir: Path | None) -> None:
    page.select_option("#filter-select", "all")
    wait_house_ready(page)
    page.locator("[data-method-btn='agent']").click()
    wait_house_ready(page)
    page.locator("[data-subset='valid']").click()
    href_3d = page.locator("a.studio-link").first.get_attribute("href")
    target_url = urllib.parse.urljoin(base_url, href_3d or "")
    studio_errors: list[str] = []
    studio_page_errors: list[str] = []
    studio_page = page.context.new_page()
    studio_page.on("pageerror", lambda err: studio_page_errors.append(str(err)))
    studio_page.on(
        "console",
        lambda msg: studio_errors.append(msg.text) if msg.type == "error" else None,
    )
    studio_page.goto(target_url, wait_until="domcontentloaded", timeout=45000)
    studio_page.wait_for_selector("#stage canvas, canvas", timeout=30000)
    studio_page.wait_for_timeout(1500)
    assert studio_page.locator("canvas").count() >= 1, f"{mode_label}: Studio 3.7 canvas missing"
    assert not studio_page_errors, f"{mode_label}: Studio 3.7 page errors: {studio_page_errors}"
    if shots_dir and mode_label == "http-desktop":
        studio_page.screenshot(path=str(shots_dir / "studio-3d-desktop.png"), full_page=False)
    studio_page.close()


def verify_gallery_flow(
    page: Page,
    base_url: str,
    mode_label: str,
    *,
    check_3d: bool = False,
    shots_dir: Path | None = None,
) -> None:
    console_errors: list[str] = []
    page_errors: list[str] = []
    net_blocked: list[str] = []
    attach_guards(page, console_errors, page_errors, net_blocked)

    page.goto(base_url, wait_until="domcontentloaded", timeout=30000)
    wait_house_ready(page)
    assert not page.locator("#error-box").is_visible(), f"{mode_label}: error-box visible!"
    assert not page.locator("#empty-filter-box").is_visible(), (
        f"{mode_label}: empty-filter-box visible!"
    )
    assert not page.locator("#empty-portfolio-banner").is_visible(), (
        f"{mode_label}: empty-portfolio-banner visible on non-empty portfolio!"
    )
    assert_no_overflow(page, f"{mode_label}:initial")
    if mode_label == "http-desktop":
        box_img = page.locator("[data-concept-card] .svg-frame img").first.bounding_box()
        box_3d = page.locator("[data-concept-card] a.studio-link").first.bounding_box()
        assert box_img and box_img["y"] + box_img["height"] <= 900, (
            f"Facade image below fold on 1440x900: {box_img}"
        )
        assert box_3d and box_3d["y"] + box_3d["height"] <= 900, (
            f"3D button below fold on 1440x900: {box_3d}"
        )
    if shots_dir:
        page.screenshot(path=str(shots_dir / f"{mode_label}-portfolio.png"), full_page=True)

    scripts = page.locator("script[data-house-script]").count()
    assert scripts >= 1, f"{mode_label}: expected lazy house <script data-house-script>"

    assert (page.locator("#kpi-houses").text_content() or "").strip().isdigit()
    assert "Портфель" in (page.text_content("body") or "")
    assert page.locator("#plan-stage svg, #plan-stage img").count() >= 1, (
        f"{mode_label}: missing plan view"
    )

    page.get_by_role("button", name="Сравнение").click()
    page.wait_for_selector("#compare-view:not([hidden])")
    assert_no_overflow(page, f"{mode_label}:compare")

    # Sync wall via facade bar (w0) and via plan wall chips (w1)
    page.locator("#wall-tabs [data-wall-btn='0']").click()
    left_w0 = page.locator("#compare-left-img").get_attribute("src") or ""
    right_w0 = page.locator("#compare-right-img").get_attribute("src") or ""
    assert "-w0.svg" in left_w0 and "-w0.svg" in right_w0, (
        f"{mode_label}: facade bar did not sync w0: {left_w0} vs {right_w0}"
    )

    page.locator("#plan-wall-links [data-wall-btn='1']").click()
    left_w1 = page.locator("#compare-left-img").get_attribute("src") or ""
    right_w1 = page.locator("#compare-right-img").get_attribute("src") or ""
    assert "-w1.svg" in left_w1 and "-w1.svg" in right_w1, (
        f"{mode_label}: plan wall link did not sync w1: {left_w1} vs {right_w1}"
    )
    if shots_dir and mode_label == "http-desktop":
        page.screenshot(path=str(shots_dir / f"{mode_label}-compare.png"), full_page=True)

    page.locator("[data-brief-btn='private']").click()
    wait_house_ready(page)
    assert_no_overflow(page, f"{mode_label}:private")
    check_studio_href(page.locator("a.studio-link").first.get_attribute("href"))

    page.get_by_role("button", name="Портфель").click()
    page.wait_for_selector("#portfolio-view:not([hidden])")
    assert page.locator("[data-concept-card]").count() >= 2, (
        f"{mode_label}: expected portfolio cards on house 1"
    )

    # Empty portfolio with valid trials must show honest banner & allow viewing valid ones
    page.select_option("#filter-select", "valid_only")
    wait_house_ready(page)
    assert page.locator("#empty-portfolio-banner").is_visible(), (
        f"{mode_label}: expected honest empty-portfolio banner"
    )
    page.locator("[data-subset='valid']").click()
    assert page.locator("[data-concept-card]").count() >= 1, (
        f"{mode_label}: must inspect valid trials when portfolio is empty"
    )
    if shots_dir and mode_label == "http-desktop":
        page.screenshot(path=str(shots_dir / f"{mode_label}-empty-valid.png"), full_page=True)

    # All 9 attempts must remain inspectable with failure diagnostics
    page.locator("[data-subset='all']").click()
    assert page.locator("[data-concept-card]").count() == 9, (
        f"{mode_label}: expected all 9 trials visible"
    )
    assert page.locator("[data-failure-diag]").count() >= 1, (
        f"{mode_label}: expected visible failure diagnostics"
    )
    assert_no_overflow(page, f"{mode_label}:all-9")

    # Honest all-failed task view (supports variable B0 slot count 7..9)
    page.select_option("#filter-select", "all_failed")
    wait_house_ready(page)
    page.locator("[data-method-btn='b0']").click()
    wait_house_ready(page)
    page.locator("[data-subset='all']").click()
    failed_count = page.locator("[data-concept-card].is-failed").count()
    assert 7 <= failed_count <= 9, (
        f"{mode_label}: expected 7..9 failed B0 trials, got {failed_count}"
    )

    if check_3d:
        verify_studio_3d(page, base_url, mode_label, shots_dir)

    assert not net_blocked, f"{mode_label}: external network blocked: {net_blocked}"
    assert not page_errors, f"{mode_label}: page errors: {page_errors}"
    assert not console_errors, f"{mode_label}: console errors: {console_errors}"


def run_modes(gallery_dir: Path, shots_dir: Path | None) -> None:
    zip_path = gallery_dir / "GF861.zip"
    assert zip_path.is_file(), f"Missing {zip_path}"
    server, http_url = start_server(gallery_dir)
    desk_vp = {"width": 1440, "height": 900}
    mob_vp = {"width": 390, "height": 844}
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
            ctx_desk = browser.new_context(viewport=desk_vp)
            verify_gallery_flow(
                ctx_desk.new_page(),
                f"{http_url}/index.html",
                "http-desktop",
                check_3d=True,
                shots_dir=shots_dir,
            )
            ctx_desk.close()

            ctx_mob = browser.new_context(viewport=mob_vp, is_mobile=True, has_touch=True)
            verify_gallery_flow(
                ctx_mob.new_page(),
                f"{http_url}/index.html",
                "http-mobile",
                shots_dir=shots_dir,
            )
            ctx_mob.close()

            with tempfile.TemporaryDirectory(prefix="gf861-zip-") as tmp:
                with zipfile.ZipFile(zip_path) as zf:
                    zf.extractall(tmp)
                file_url = (Path(tmp) / "index.html").as_uri()
                ctx_file = browser.new_context(viewport=desk_vp)
                verify_gallery_flow(
                    ctx_file.new_page(), file_url, "file-zip-desktop", check_3d=True
                )
                ctx_file.close()

                ctx_file_mob = browser.new_context(viewport=mob_vp, is_mobile=True, has_touch=True)
                verify_gallery_flow(ctx_file_mob.new_page(), file_url, "file-zip-mobile")
                ctx_file_mob.close()

            browser.close()
    finally:
        server.shutdown()


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(
            "Usage: python3 tests/gf861_browser.py <gallery_dir> [--shots <dir>]",
            file=sys.stderr,
        )
        return 2
    gallery_dir = Path(argv[1]).resolve()
    assert (gallery_dir / "index.html").is_file(), f"Missing {gallery_dir / 'index.html'}"
    shots_dir: Path | None = None
    if "--shots" in argv:
        idx = argv.index("--shots")
        if idx + 1 < len(argv):
            shots_dir = Path(argv[idx + 1]).resolve()
            shots_dir.mkdir(parents=True, exist_ok=True)
    run_modes(gallery_dir, shots_dir)
    print("gf861_browser PASS: http/file-zip × desktop/mobile + Studio 3.7 3D")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
