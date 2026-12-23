"""Playwright E2E check for standalone GF8.33 gallery (48 houses, 5 methods, desktop + mobile)."""

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def wait_images_loaded(page, timeout_ms: int = 30000):
    js = """() => {
        const imgs = [...document.querySelectorAll('.pair img')];
        return imgs.length === 2 && imgs.every((img) => img.complete && img.naturalWidth > 0);
    }"""
    page.wait_for_function(js, timeout=timeout_ms)


def verify(html_path: Path, shot_path: Path):
    if not html_path.exists():
        print(f"SKIP: gallery HTML not found: {html_path}")
        return

    url = html_path.resolve().as_uri()
    shot_path.parent.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 980})
        page.on("pageerror", lambda err: errors.append(f"pageerror: {err}"))
        page.on(
            "console",
            lambda msg: errors.append(f"console.error: {msg.text}")
            if msg.type == "error"
            else None,
        )

        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        wait_images_loaded(page)

        assert page.locator("#house option").count() == 48, "Expected 48 houses in #house"
        assert page.locator("#methods button").count() == 5
        assert page.locator("#methods button[value='net']").get_attribute("aria-pressed") == "true"
        assert page.locator("#walls button").count() >= 1
        assert page.locator("#summary tbody tr").count() == 5
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

        page.screenshot(path=str(shot_path), full_page=True)

        # Switch to control method and wall
        page.locator("#methods button[value='control']").click()
        wait_images_loaded(page)
        if page.locator("#walls button").count() >= 2:
            page.locator("#walls button").nth(1).click()
            wait_images_loaded(page)

        # Switch to first non-disabled non-all filter (if any) and return to all
        available = page.locator("#filter option:not([disabled]):not([value='all'])")
        if available.count() >= 1:
            val = available.first.get_attribute("value")
            page.select_option("#filter", val)
            wait_images_loaded(page)
            page.select_option("#filter", "all")
            wait_images_loaded(page)
        assert page.locator("#house option").count() == 48

        # Verify hash navigation (#id/wall)
        first_id = page.locator("#house option").first.get_attribute("value")
        target_hash = f"#{first_id}/1"
        page.evaluate("h => { location.hash = h; }", target_hash)
        page.wait_for_function(
            "h => document.getElementById('link')?.textContent?.trim() === h",
            arg=target_hash,
            timeout=15000,
        )
        wait_images_loaded(page)

        # Mobile layout check (390px)
        mobile = browser.new_page(viewport={"width": 390, "height": 844})
        mobile.on("pageerror", lambda err: errors.append(f"mobile pageerror: {err}"))
        mobile.goto(f"{url}{target_hash}", wait_until="domcontentloaded", timeout=30000)
        wait_images_loaded(mobile)
        assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        mobile.close()

        page.close()
        browser.close()

    assert not errors, f"Browser errors: {errors}"
    print(f"GF8.33 PLAYWRIGHT OK -> {shot_path}")


if __name__ == "__main__":
    html = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("outputs/gf833/index.html")
    shot = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("outputs/gf833/example.png")
    verify(html, shot)
