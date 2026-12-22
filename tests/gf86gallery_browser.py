"""Open the recorded trace, corrected entrance and image checks on two screen sizes."""

from pathlib import Path

from gf84gallery_browser import start_server, wait_viewports_ready
from playwright.sync_api import sync_playwright


def ready(page, key):
    page.wait_for_function("k=>document.body.dataset.selection===k", arg=key, timeout=90000)
    wait_viewports_ready(page, 90000)
    assert page.locator("#diagnostics .row").count() == 12
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert "#gf25=" in page.locator("#afterLink").get_attribute("href")


def exercise(page, url, root):
    page.goto(url + "/#h02/garden/expanded", wait_until="domcontentloaded")
    ready(page, "h02/garden/expanded")
    assert "S 100" in page.locator("#current").inner_text()
    assert page.locator("#trail .row").count() == 4
    page.screenshot(path=str(root / "garden.png"))
    page.locator('[data-mode="locked"]').click()
    ready(page, "h02/garden/locked")
    page.evaluate("location.hash='h11/roof/expanded'")
    ready(page, "h11/roof/expanded")
    before = page.locator("#afterLink").get_attribute("href")
    page.locator('[data-mode="repair"]').click()
    ready(page, "h11/roof/repair")
    assert before != page.locator("#afterLink").get_attribute("href")
    page.screenshot(path=str(root / "repair.png"))
    page.locator("#example").click()
    ready(page, "h11/color/keep")
    page.wait_for_function("""() => {
        const imgs = [...document.querySelectorAll('#observations img')];
        return imgs.length === 3 && imgs.every(img => img.naturalWidth === 224)
    }""")
    page.locator("#observations").screenshot(path=str(root / "critic.png"))
    page.set_viewport_size({"width": 390, "height": 844})
    page.locator('[data-mode="expert"]').click()
    ready(page, "h11/color/expert")
    page.screenshot(path=str(root / "mobile.png"))


def main():
    root = Path("outputs/gf86")
    server, url = start_server(root / "web")
    errors = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=True,
                args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl"],
            )
            page = browser.new_page(viewport={"width": 1360, "height": 980})
            page.on("pageerror", lambda e: errors.append(str(e)))
            exercise(page, url, root)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    assert not errors, errors
    print("GF8.6 PLAYWRIGHT OK")


if __name__ == "__main__":
    main()
