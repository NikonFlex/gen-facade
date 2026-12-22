"""Render shuffled elevation pairs, leaving the answer key unopened."""

from pathlib import Path

from playwright.sync_api import sync_playwright

root = Path("outputs/gf811/blind").resolve()
with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox"])
    page = browser.new_page(viewport={"width": 1180, "height": 920})
    page.goto((root / "index.html").as_uri())
    assert page.locator("section").count() == 15
    assert page.evaluate("[...document.images].every(i => i.naturalWidth > 0)")
    for i in range(5):
        page.screenshot(
            path=root / f"set{i}.png",
            clip=dict(x=0, y=879 * i, width=1180, height=879),
            full_page=True,
        )
    browser.close()

with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox"])
    page = browser.new_page(viewport={"width": 1040, "height": 920}, device_scale_factor=0.8)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto((root.parent / "index.html").as_uri())
    assert "Принято" in page.locator("#response").inner_text()
    assert "45 из 72" in page.locator("tbody").inner_text()
    page.screenshot(path=root.parent / "screen.png", full_page=True)
    page.locator("#steps button").first.click()
    assert "исчезли" in page.locator("#response").inner_text()
    page.screenshot(path=root.parent / "declined.png")
    page.select_option("#wall", index=3)
    page.locator("#steps button").nth(1).click()
    assert "спальни" in page.locator("#response").inner_text()
    page.select_option("#series", index=1)
    assert "316 из 447" in page.locator("tbody").inner_text()
    page.locator("#prev").click()
    page.locator("summary").click()
    assert "491-h20" in page.locator("#explain").inner_text()
    page.locator("#next").click()
    assert not page.locator("#explain").is_visible()
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    assert not errors, errors
    browser.close()
    print("GF8.11 desktop and mobile OK")
