"""Check the self-contained critic report, including navigation and the small screen."""

from pathlib import Path

from playwright.sync_api import sync_playwright

root = Path("outputs/gf812").resolve()
with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox"])
    for width in [1160, 390]:
        page = browser.new_page(viewport={"width": width, "height": 940})
        errors = []
        page.on("pageerror", lambda e, sink=errors: sink.append(str(e)))
        page.goto((root / "index.html").as_uri())
        page.select_option("#set", "replay")
        assert page.locator("#case option").count() == 15
        page.locator("article img").first.wait_for()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.screenshot(path=root / f"view-{width}.png", full_page=True)
        for i in range(15):
            page.select_option("#case", str(i))
            page.evaluate("Promise.all(Array.from(document.images, img => img.decode()))")
            assert page.locator("article img").count() >= 2
        page.select_option("#set", "main")
        assert page.locator("#case option").count() > 0
        assert page.locator("article img").count() == 4
        page.screenshot(path=root / f"crop-{width}.png", full_page=True)
        page.select_option("#set", "review")
        assert page.locator("#case option").count() == 23
        page.evaluate("Promise.all(Array.from(document.images, img => img.decode()))")
        page.screenshot(path=root / f"review-{width}.png", full_page=True)
        page.select_option("#set", "joint")
        assert page.locator("article img").count() == 4
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors, errors
        page.close()
    browser.close()
print("GF8.12 browser OK")
