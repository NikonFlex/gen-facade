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
