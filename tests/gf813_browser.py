"""Open all GF8.13 examples locally, including narrow screens."""

from pathlib import Path

from playwright.sync_api import sync_playwright

root = Path("outputs/gf813").resolve()
with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox"])
    for width in [1160, 390]:
        page = browser.new_page(viewport={"width": width, "height": 940})
        errors = []
        page.on("pageerror", lambda e, sink=errors: sink.append(str(e)))
        page.goto((root / "index.html").as_uri())
        page.set_default_timeout(4000)
        options = page.locator("#case option").count()
        assert options >= 6
        assert "оси между этажами" in page.locator("article").inner_text()
        assert "симметрия" in page.locator("article").inner_text()
        for value in ["hold", "menu", "transfer"]:
            page.select_option("#set", value)
            assert page.locator("#summary table tr").count() == 4
        for i in range(options):
            page.select_option("#case", str(i))
            page.evaluate("Promise.all(Array.from(document.images, img => img.decode()))")
            assert page.locator("article img").count() == 2
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if i == 0:
                page.screenshot(path=root / f"view-{width}.png", full_page=True)
        page.click("#next")
        assert page.locator("#case").input_value() == "0"
        assert not errors, errors
        page.close()
    browser.close()
print("GF8.13 browser OK", options)
