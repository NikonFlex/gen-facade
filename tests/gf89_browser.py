from pathlib import Path

from playwright.sync_api import sync_playwright

d = Path("outputs/gf89").resolve()
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"])
    page = b.new_page(viewport={"width": 1100, "height": 920})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto((d / "index.html").as_uri())
    assert page.locator("#house option").count() == 149
    assert "23,7" in page.locator("details").first.inner_text()
    assert "S 100" in page.locator("article").last.inner_text()
    page.screenshot(path=d / "screen.jpg", quality=84)
    page.select_option("#house", "491-h01")
    page.select_option("#target", "15")
    page.locator("article select").last.select_option("hybrid")
    page.select_option("#group", "reserve")
    assert "87" in page.locator("tbody tr").last.inner_text()
    page.set_viewport_size({"width": 390, "height": 850})
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    assert not errors, errors
    print("149 houses, 8 methods, desktop & mobile OK")
    b.close()
