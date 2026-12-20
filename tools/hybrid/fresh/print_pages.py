"""Локальная печать отчётов Chromium с проверкой загрузки ресурсов."""
from contextlib import contextmanager

from playwright.sync_api import sync_playwright


@contextmanager
def chromium(*args):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=list(args))
        try:
            yield browser
        finally:
            browser.close()


def print_page(source, target, images=None, check_height=False):
    with chromium() as browser:
        page = browser.new_page(offline=True)
        page.goto(source.as_uri())
        page.evaluate("Promise.all(Array.from(document.images, i=>i.decode()))")
        if images is not None and page.locator("img").count() != images:
            raise ValueError("Неполная анкета")
        if check_height and page.evaluate(
            "Array.from(document.querySelectorAll('section')).some("
            "s=>s.scrollHeight>s.clientHeight+1)"
        ):
            raise ValueError("Переполнение страницы")
        page.pdf(path=target, prefer_css_page_size=True, print_background=True)
