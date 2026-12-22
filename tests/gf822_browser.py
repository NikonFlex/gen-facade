"""Compare the GF8.22 offline gallery to its local source at two screen sizes."""

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path("outputs/gf822").resolve()
STAGES = ("base", "first", "best")
BEST = STAGES[-1]
NAMES = {
    "shutters": "Ставни",
    "flowers": "Цветочницы",
    "caps": "Сандрики",
    "same": "Нет новой детали",
}
EXPECTED = ["shutters", "same"]
CONSOLE_ERROR = "error"


def percent(cell, expected):
    shown = cell.inner_text().removeprefix("S ").removesuffix("%")
    assert abs(float(shown.replace(",", ".")) - expected) < 0.005001, (shown, expected)


def check_summary(page, houses):
    for stage in STAGES:
        variants = [h[stage] for h in houses]
        cells = page.locator(f'#summary [data-stage="{stage}"] td')
        full = sum(v["s"] == 100 for v in variants)
        assert cells.nth(0).inner_text() == f"{full} / {len(houses)}"
        for i, key in enumerate(("s", "a"), 1):
            percent(cells.nth(i), sum(v[key] for v in variants) / len(houses))
    pairs = [w for h in houses for w in h.get("vision", [])]
    for key in ("direct", "isolated"):
        if pairs:
            count = sum(w[key] == EXPECTED for w in pairs)
            assert f"{count} из {len(pairs)}" in page.locator("#checks").inner_text()


def check_card(card, variant):
    img = card.locator("img")
    assert img.is_visible() and img.evaluate("el=>el.naturalWidth>0")
    assert img.get_attribute("src") == "data:image/png;base64," + variant["image"]
    assert card.locator(".label").text_content() == variant["label"]
    for key in ("s", "a", "width", "shutters", "finish", "loss"):
        percent(card.locator("." + key), variant[key])


def check_vision(page, samples):
    assert page.locator("#vision").is_visible() == bool(samples)
    rows = page.locator("#vision tbody tr")
    assert rows.count() == len(samples)
    for i, sample in enumerate(samples):
        row = rows.nth(i)
        assert int(row.locator("th").inner_text()) == sample["opening"] + 1
        answers = sample["direct"] + sample["isolated"]
        assert row.locator("td").all_text_contents() == [NAMES[a] for a in answers]
        errors = [a != b for a, b in zip(answers, EXPECTED * 2, strict=True)]
        assert row.locator("td").evaluate_all("cells=>cells.map(c=>c.matches('.error'))") == errors


def check_page(page, house, stage):
    route = f"#{house['id']}/{stage}"
    page.wait_for_function(
        "h=>location.hash===h && document.getElementById('link').hash===h", arg=route
    )
    page.evaluate("Promise.all(Array.from(document.images,img=>img.decode()))")
    assert page.input_value("#house") == house["id"]
    assert page.locator("#stages [aria-pressed=true]").get_attribute("value") == stage
    assert page.locator("#summary tr.active").get_attribute("data-stage") == stage
    assert page.locator("#issues li").all_text_contents() == house["issues"]
    assert page.locator("#issues").is_visible() == bool(house["issues"])
    check_card(page.locator("#base"), house["base"])
    check_card(page.locator("#choice"), house[stage])
    check_vision(page, house.get("vision", []) if stage == BEST else [])
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def has_error(house):
    return any(
        sample[key] != EXPECTED
        for sample in house.get("vision", [])
        for key in ("direct", "isolated")
    )


def check_filters(page, houses, gains):
    for key, group in {
        "gain": gains,
        "partial": [h for h in houses if h["best"]["s"] < 100],
        "errors": [h for h in houses if has_error(h)],
        "all": houses,
    }.items():
        assert page.locator(f'#filter option[value="{key}"]').is_disabled() == (not group)
        if not group:
            continue
        selected = next((h for h in group if h["id"] == page.input_value("#house")), group[0])
        page.select_option("#filter", key)
        check_page(page, selected, BEST)
        assert page.locator("#house option").all_text_contents() == [h["id"] for h in group]


def exercise(page, houses, width):
    gains = [h for h in houses if h["best"]["s"] > h["first"]["s"]]
    initial = next((h for h in gains if h["best"]["s"] == 100), (gains or houses)[0])
    check_page(page, initial, BEST)
    check_summary(page, houses)
    if width == 1160:
        page.screenshot(path=ROOT / "example.png", full_page=True)
    other = next(h for h in houses if h["id"] != initial["id"])
    page.select_option("#house", other["id"])
    check_page(page, other, BEST)
    for stage in STAGES:
        page.click(f'#stages [value="{stage}"]')
        check_page(page, other, stage)
    check_filters(page, houses, gains)
    target = next((h for h in houses if h.get("vision")), initial)
    page.evaluate("h=>location.hash=h", f"#{target['id']}/best")
    check_page(page, target, BEST)
    page.reload()
    check_page(page, target, BEST)


def run(browser, cases, width):
    page = browser.new_page(viewport={"width": width, "height": 940})
    errors = []

    def log(message):
        if message.type == CONSOLE_ERROR:
            errors.append(message.text)

    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("console", log)
    page.goto((ROOT / "index.html").as_uri())
    exercise(page, cases, width)
    page.close()
    assert not errors, errors


if __name__ == "__main__":
    data = json.loads((ROOT / "gallery.json").read_text(encoding="utf-8"))
    with sync_playwright() as pw:
        chromium = pw.chromium.launch(args=["--no-sandbox"])
        for size in (1160, 390):
            run(chromium, data["cases"], size)
        chromium.close()
    print("GF822 PLAYWRIGHT OK")
