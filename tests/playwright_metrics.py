"""Запуск с работающей смотрелкой — python3 tests/playwright_metrics.py http://127.0.0.1:8000."""

import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright


def check_summary(page: Page) -> None:
    page.get_by_text("Главный вывод", exact=True).wait_for(timeout=5000)
    assert page.locator(".mb-chart progress").count() == 20
    assert page.locator(".mb-group").count() == 4
    assert page.locator(".mb-ours .mb-second").count() >= 1
    assert "dev_axes" in page.locator(".mb-take").inner_text()
    assert page.locator(".mb-ci:visible").count() == 0
    assert "95%" in page.locator(".mb-ours td[title]").first.get_attribute("title")
    page.get_by_label("Показать 95% ДИ").check()
    assert page.locator(".mb-ci:visible").count() > 0
    page.get_by_text("Показать все 6", exact=False).click()
    assert page.locator(".mb-parsers tbody tr:visible").count() == 6
    for width in (1280, 1024, 390):
        page.set_viewport_size({"width": width, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        assert page.locator(".mb-board").evaluate_all(
            "els => els.every(e => e.scrollWidth <= e.clientWidth)"
        )
    page.get_by_text("blind", exact=True).click()
    assert "FID, KID, c2st" in page.locator(".mb-take").inner_text()
    page.get_by_text("common-valid", exact=True).click()
    assert "58" in page.locator(".mb-take").inner_text()


def main() -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 1100})
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.goto(sys.argv[1] + "/lab#metrics")
        page.locator(".lab-m-subtabs").wait_for()
        page.screenshot(path=Path("tmp/metrics.png"), full_page=True)
        check_summary(page)
        page.set_viewport_size({"width": 1440, "height": 900})
        for tab in page.locator("[data-sub]:not([data-sub=summary])").all():
            tab.click()
            page.get_by_text("Что сравниваем", exact=False).wait_for()
            page.wait_for_load_state("networkidle")
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    main()
