"""Дымовой прогон изолированного профиля. Ответы в памяти, не данные исследования."""

# ruff: noqa: S101
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def inspect(page, folder):
    page.goto((folder / "pilot935.html").resolve().as_uri())
    page.locator("#start").dispatch_event("click")
    assert page.is_disabled("#next")
    page.locator("[data-k=a][value=no]").dispatch_event("click")
    page.reload()
    page.locator("#start").dispatch_event("click")
    assert page.locator("[aria-pressed=true]").count() == 1
    page.locator("#pause").dispatch_event("click")
    assert "0 из 18" in page.inner_text("#result")
    page.locator("#resume").dispatch_event("click")
    page.locator("#zoom").dispatch_event("click")
    page.locator("#zoom").dispatch_event("click")
    page.screenshot(path=folder / "check.png", full_page=True)
    for _ in range(18):
        assert page.locator("svg").count() == 2
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        page.locator("[data-k=a][value=no]").dispatch_event("click")
        page.locator("[data-k=b][value=yes]").dispatch_event("click")
        page.locator("[data-k=pick][value=tie]").dispatch_event("click")
        page.locator("#next").dispatch_event("click")
    with page.expect_download() as download:
        page.locator("#download").dispatch_event("click")
    data = json.loads(download.value.path().read_text())
    assert len(data["answers"]) == 18 and all(r["ms"] > 0 for r in data["answers"])
    assert data["version"] == json.loads((folder / "private.json").read_text())["version"]
    print(page.viewport_size, page.inner_text("#result"))


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    for w, h in [(390, 844), (1280, 800)]:
        inspect(browser.new_page(viewport=dict(width=w, height=h)), Path(sys.argv[1]))
    browser.close()
