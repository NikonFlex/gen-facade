"""Playwright E2E check for standalone GF8.27 gallery (96 houses, desktop + mobile, file://)."""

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

        assert page.locator("#house option").count() == 96, "Expected 96 houses in #house"
        assert page.locator("#walls button").count() >= 1
        assert "окна гостиных" in page.locator("#wallNote").inner_text()
        assert page.locator("#summary tbody tr").count() == 2
        assert page.locator("#budgetsTable tbody tr").count() == 4
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

        page.screenshot(path=str(shot_path), full_page=True)

        # Switch series and status filter, then return to all
        page.select_option("#series", "631")
        wait_images_loaded(page)
        assert page.locator("#house option").count() == 48

        page.select_option("#series", "621")
        wait_images_loaded(page)
        assert page.locator("#house option").count() == 48

        page.select_option("#series", "all")
        wait_images_loaded(page)
        assert page.locator("#house option").count() == 96

        # Switch wall if more than 1 wall is present
        if page.locator("#walls button").count() >= 2:
            page.locator("#walls button").nth(1).click()
            wait_images_loaded(page)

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
    print(f"GF8.27 PLAYWRIGHT OK -> {shot_path}")


if __name__ == "__main__":
    html = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("outputs/gf827/index.html")
    shot = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("outputs/gf827/example.png")
    verify(html, shot)
