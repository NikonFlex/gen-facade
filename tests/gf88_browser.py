"""Offline inspection of neural and rule trajectories at both screen sizes."""

from pathlib import Path

from playwright.sync_api import sync_playwright


def main():
    root = Path("outputs/gf88")
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for w in (1090, 390):
            page = browser.new_page(viewport={"width": w, "height": 920}, offline=True)
            errors = []
            page.on("pageerror", lambda e, dest=errors: dest.append(str(e)))
            page.goto((root / "index.html").resolve().as_uri())
            assert page.locator("#job option").count() == 216
            assert page.locator("figure img").count() == 2
            page.wait_for_function("Array.from(document.images).every(i=>i.naturalWidth>0)")
            if w > 400:
                page.screenshot(path=root / "screen.jpg", quality=80, full_page=True)
            for i in [0, 107, 215]:
                page.select_option("#job", index=i)
                for name in ["previous", "geometry", "static", "greedy", "hybrid", "neural"]:
                    page.select_option("#method", value=name)
                    assert page.locator("#steps tr").count() == 4
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            assert not errors, errors
            print("GF8.8 browser OK", w)
            page.close()
        browser.close()


if __name__ == "__main__":
    main()
