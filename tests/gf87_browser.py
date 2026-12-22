"""Check the self-contained experiment report with no network access."""

from pathlib import Path

from playwright.sync_api import sync_playwright


def main():
    root = Path("outputs/gf87")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        for width in [1120, 390]:
            page = browser.new_page(viewport={"width": width, "height": 900}, offline=True)
            errors = []
            page.on("pageerror", lambda error, dest=errors: dest.append(str(error)))
            page.goto((root / "overview.html").resolve().as_uri())
            assert page.evaluate("Array.from(document.images).every(i=>i.naturalWidth>0)")
            menus = page.locator("select")
            assert menus.count() == 2
            for i, size in enumerate([10, 5]):
                menu = menus.nth(i)
                panels = menu.locator("..").locator("article")
                assert panels.count() == size
                for index in reversed(range(size)):
                    menu.select_option(index=index)
                    assert panels.nth(index).is_visible()
                    assert page.locator("article:visible").count() == 2
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            assert not errors, errors
            if width > 400:
                page.screenshot(path=root / "preview.jpg", full_page=True, quality=82)
                page.locator("#pitch").screenshot(path=root / "pitch.png")
            page.close()
            print("GF8.7 OK", width)
        browser.close()


if __name__ == "__main__":
    main()
