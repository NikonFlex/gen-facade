"""Verify the offline decor panel against its source, including hash navigation."""

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path("outputs/gf820").resolve()
METHODS = ("direct", "rule", "net", "net2", "rule2", "oracle")
CONSOLE_ERROR = "error"


def check_number(locator, number, precision):
    actual = float(locator.inner_text().removesuffix("%").replace(",", "."))
    assert abs(actual - number) <= 0.5 * 10 ** (-precision) + 1e-8, (actual, number)


def check_table(page, cases):
    assert page.locator("#summary tbody tr").count() == len(METHODS)
    for name in METHODS:
        cells = page.locator(f'#summary tr[data-method="{name}"] td')
        full = [c for c in cases if c[name]["s"] == 100]
        assert int(cells.nth(0).inner_text()) == len(full)
        assert int(cells.nth(1).inner_text()) == sum(c["base"]["s"] < 100 for c in full)
        for i, key in enumerate(("s", "a"), 2):
            mean = sum(c[name][key] for c in cases) / len(cases)
            check_number(cells.nth(i), mean, 2)


def check_sheet(card, variant, images):
    img = card.locator("img")
    assert img.is_visible() and img.evaluate("el => el.naturalWidth > 0")
    src = "data:image/png;base64," + images[variant["image"]]
    assert img.get_attribute("src") == src, variant["image"]
    coverage = f"{variant['covered']} из {variant['total']}" if variant["total"] else "Без окон"
    assert card.locator(".coverage").text_content() == coverage
    for key in ("s", "a"):
        check_number(card.locator(".score-" + key), variant[key], 1)
    check_number(card.locator(".loss"), variant["loss"], 2)


def check_attempts(page, variant):
    assert page.locator("#reason").text_content() == variant["reason"]
    rows = page.locator("#attempts li")
    assert rows.count() == len(variant["attempts"])
    for i, attempt in enumerate(variant["attempts"]):
        row = rows.nth(i)
        assert row.get_attribute("class") == ("pass" if attempt["ok"] else "fail")
        assert attempt["reason"] in row.text_content()


def check_case(page, item, method, images):
    link = f"#{item['id']}/{item['job']}/{method}"
    page.wait_for_function(
        "hash=>location.hash===hash && document.getElementById('link').hash===hash", arg=link
    )
    page.evaluate("Promise.all(Array.from(document.images,img=>img.decode()))")
    assert page.input_value("#house") == item["id"]
    assert page.input_value("#job") == item["job"]
    assert page.input_value("#method") == method
    assert page.locator("#summary tr.active").get_attribute("data-method") == method
    check_sheet(page.locator("#base"), item["base"], images)
    check_sheet(page.locator("#choice"), item[method], images)
    check_attempts(page, item[method])
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def exercise(page, data, width):
    cases, images = data["cases"], data["images"]
    panel = {(c["id"], c["job"]): c for c in cases}
    initial = page.input_value("#house"), page.input_value("#job")
    wins = [
        c
        for c in cases
        if c["net"]["s"] > c["direct"]["s"] and c["base"]["image"] != c["net"]["image"]
    ]
    if wins:
        assert panel[initial] == wins[0]
        assert page.input_value("#method") == "net"
    check_table(page, cases)
    check_case(page, panel[initial], page.input_value("#method"), images)
    if width == 1160:
        page.screenshot(path=ROOT / "example.png", full_page=True)
    if wins:
        assert page.locator("#highlight").count() == 1
        page.click("#highlight")
        assert page.locator("#choice canvas").is_visible()
        assert page.locator("#choice canvas").evaluate("el => +el.dataset.pixels > 0")
        if width == 1160:
            page.screenshot(path=ROOT / "highlight.png", full_page=True)
        page.click("#highlight")
        assert page.locator("#choice img").is_visible()
    house = next(c["id"] for c in cases if c["id"] != initial[0])
    page.select_option("#house", house)
    check_case(page, panel[house, initial[1]], page.input_value("#method"), images)
    for job in ("flowers", "shutters", "caps"):
        page.select_option("#job", job)
        for method in METHODS:
            page.select_option("#method", method)
            check_case(page, panel[house, job], method, images)
    target = panel[initial]
    page.evaluate("hash=>location.hash=hash", f"#{target['id']}/{target['job']}/net2")
    check_case(page, target, "net2", images)
    page.reload()
    check_case(page, target, "net2", images)


def run(browser, data, width):
    page = browser.new_page(viewport={"width": width, "height": 940})
    errors = []

    def capture(message):
        if message.type == CONSOLE_ERROR:
            errors.append(message.text)

    page.on("console", capture)
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto((ROOT / "index.html").as_uri())
    exercise(page, data, width)
    page.close()
    assert not errors, errors


if __name__ == "__main__":
    payload = json.loads((ROOT / "gallery.json").read_text(encoding="utf-8"))
    with sync_playwright() as pw:
        chromium = pw.chromium.launch(args=["--no-sandbox"])
        for size in (1160, 390):
            run(chromium, payload, size)
        chromium.close()
    print("GF820 PLAYWRIGHT OK")
