"""Check the self-contained finish gallery against the saved research panel."""

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path("outputs/gf819").resolve()
METHODS = ("direct", "net", "rule", "oracle")
CONSOLE_ERROR = "error"


def check_number(locator, expected, digits):
    actual = float(locator.inner_text().removesuffix("%").replace(",", "."))
    assert abs(actual - expected) <= 0.5 * 10 ** (-digits) + 1e-8, (actual, expected)


def check_scores(container, record, digits):
    for metric in ("s", "a"):
        check_number(container.locator(".score-" + metric), record[metric], digits)


def check_summary(page, data):
    assert page.locator("#summary tbody tr").count() == len(METHODS)
    for name in METHODS:
        stats = data["stats"][name]
        row = page.locator(f'#summary tr[data-method="{name}"]')
        assert row.locator(".full").inner_text() == f"{stats['full']} / {len(data['cases'])}"
        check_scores(row, stats, 2)


def check_card(card, record, images):
    image = card.locator("img")
    assert image.is_visible() and image.evaluate("el => el.naturalWidth > 0")
    expected = "data:image/png;base64," + images[record["image"]]
    assert image.get_attribute("src") == expected, record["image"]
    check_scores(card, record, 1)
    check_number(card.locator(".share"), 100 * record["share"], 1)
    if record["contrast"] is None:
        assert card.locator(".contrast").inner_text() == "Нет замера"
    else:
        check_number(card.locator(".contrast"), record["contrast"], 3)
    for key in ("material", "theme"):
        assert card.locator("." + key).text_content() == record[key]
    belt = "Сужен до 60 см" if record["reduce"] else "Без сужения"
    assert card.locator(".belt").inner_text() == belt
    if record["reason"]:
        assert card.locator(".reason").text_content() == record["reason"]


def check_page(page, case, method, images):
    page.evaluate("Promise.all(Array.from(document.images,img=>img.decode()))")
    assert page.locator("figure img").count() == 3
    assert page.input_value("#house") == case["id"]
    assert page.input_value("#job") == case["job"]
    assert page.input_value("#allowed") == str(case["allowed"]).lower()
    assert page.input_value("#method") == method
    assert page.locator("#request").text_content() == case["text"]
    if method in METHODS:
        assert page.locator("#summary tr.active").get_attribute("data-method") == method
    else:
        assert page.locator("#diagnosis").is_visible()
    for card, result in (("base", "base"), ("direct", "direct"), ("choice", method)):
        check_card(page.locator("#" + card), case[result], images)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def exercise(page, data, width):
    cases = data["cases"]
    images = data["images"]
    panel = {(c["id"], c["job"], c["allowed"]): c for c in cases}
    candidates = (c for c in cases if c["net"]["s"] == 100 and c["net"]["reduce"])
    initial = next((c for c in candidates if c["direct"]["s"] < 100), cases[0])
    house, job = initial["id"], initial["job"]
    assert page.locator("#house option").count() == len({c["id"] for c in cases})
    check_summary(page, data)
    check_page(page, initial, "net", images)
    page.screenshot(path=ROOT / f"initial-{width}.png", full_page=True)
    for allowed in (False, True):
        page.select_option("#allowed", str(allowed).lower())
        check_page(page, panel[house, job, allowed], "net", images)
        if not allowed:
            page.screenshot(path=ROOT / f"strict-{width}.png", full_page=True)
    if "review" in data:
        page.select_option("#method", "checked")
        page.select_option("#allowed", "false")
        check_page(page, panel[house, job, False], "checked", images)
        page.screenshot(path=ROOT / f"checked-{width}.png", full_page=True)
        page.select_option("#allowed", "true")
        page.select_option("#method", "net")
        hidden = next(c for c in cases if c["checked"]["source"] == "hold")
        page.select_option("#house", hidden["id"])
        page.select_option("#allowed", str(hidden["allowed"]).lower())
        page.select_option("#job", hidden["job"])
        page.select_option("#method", "checked")
        check_page(page, hidden, "checked", images)
        assert "закрывает" in page.locator("#choice .reason").inner_text()
        page.select_option("#method", "net")
        page.select_option("#allowed", "true")
        page.select_option("#job", job)
    other = next(c["id"] for c in cases if c["id"] != house)
    page.select_option("#house", other)
    check_page(page, panel[other, job, True], "net", images)
    for task in ("brick", "plaster", "wood"):
        page.select_option("#job", task)
        for method in ("rule", "oracle", "net"):
            page.select_option("#method", method)
            check_page(page, panel[other, task, True], method, images)


def run(browser, data, width):
    page = browser.new_page(viewport={"width": width, "height": 940})
    errors = []

    def console_error(message):
        if message.type == CONSOLE_ERROR:
            errors.append(message.text)

    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("console", console_error)
    try:
        page.goto((ROOT / "index.html").as_uri())
        exercise(page, data, width)
        assert not errors, errors
    finally:
        page.close()


if __name__ == "__main__":
    import sys

    filename = "reviewed.json" if "--review" in sys.argv else "gallery.json"
    payload = json.loads((ROOT / filename).read_text(encoding="utf-8"))
    with sync_playwright() as pw:
        chromium = pw.chromium.launch(args=["--no-sandbox"])
        for size in (1160, 390):
            run(chromium, payload, size)
        chromium.close()
    print("GF819 PLAYWRIGHT OK")
