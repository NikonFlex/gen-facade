"""Cross-check the offline GF8.21 page with the original drawings and predictions."""

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path("outputs/gf821").resolve()
STAGES = ("base", "standard", "repair")
CONSOLE_ERROR = "error"


def check_number(locator, number, precision=2):
    actual = float(locator.inner_text().removesuffix("%").replace(",", "."))
    assert abs(actual - number) <= 0.5 * 10 ** (-precision) + 1e-8, (actual, number)


def check_table(page, cases):
    for stage in STAGES:
        variants = [c[stage] for c in cases]
        windows = [w for v in variants for w in v["windows"]]
        cells = page.locator(f'#summary tr[data-stage="{stage}"] td')
        assert int(cells.nth(0).inner_text()) == sum(v["s"] == 100 for v in variants)
        check_number(cells.nth(1), sum(v["s"] for v in variants) / len(cases))
        assert int(cells.nth(2).inner_text()) == sum(w["yes"] and not w["found"] for w in windows)
        assert int(cells.nth(3).inner_text()) == sum(w["found"] and not w["yes"] for w in windows)
        assert int(cells.nth(4).inner_text()) == sum(w["weak"] for w in windows)


def check_sheet(card, variant, images):
    img = card.locator("img")
    assert img.is_visible() and img.evaluate("el => el.naturalWidth > 0")
    src = "data:image/png;base64," + images[variant["image"]]
    assert img.get_attribute("src") == src, variant["image"]
    for key in ("label", "reason"):
        assert card.locator("." + key).text_content() == variant[key]
    for key in ("s", "a", "loss"):
        check_number(card.locator("." + key), variant[key])


def check_case(page, item, stage, images):
    link = f"#{item['id']}/{item['job']}/{stage}"
    page.wait_for_function(
        "hash=>location.hash===hash && document.getElementById('link').hash===hash", arg=link
    )
    page.evaluate("Promise.all(Array.from(document.images,img=>img.decode()))")
    assert page.input_value("#house") == item["id"]
    assert page.input_value("#job") == item["job"]
    assert page.locator("#stages [aria-pressed=true]").get_attribute("value") == stage
    assert page.locator("#summary tr.active").get_attribute("data-stage") == stage
    reference = {
        "base": "standard",
        "standard": "base",
        "repair": "standard" if item["standard"]["image"] != item["repair"]["image"] else "base",
    }
    check_sheet(page.locator("#reference"), item[reference[stage]], images)
    check_sheet(page.locator("#choice"), item[stage], images)
    labels = {
        "flowers": "Цветочницы",
        "caps": "Сандрики",
        "shutters": "Ставни",
        "same": "Изменения нет",
    }
    changed = json.loads((ROOT / "changes.json").read_text()).get(item[stage]["image"], {})
    delta = page.locator("#delta")
    assert delta.count() == 1 and delta.is_visible() == bool(changed)
    for opening, label in changed.items():
        assert f"№ {int(opening) + 1} — {labels[label]}" in delta.inner_text()
    rows = page.locator("#windows tbody tr")
    windows = item[stage]["windows"]
    assert rows.count() == max(1, len(windows))
    for i, win in enumerate(windows):
        row = rows.nth(i)
        assert row.locator("th").inner_text() == f"№ {win['opening'] + 1}"
        cells = row.locator("td")
        assert cells.nth(0).text_content() == ("Есть" if win["yes"] else "Нет")
        check_number(cells.nth(1), win["score"], 3)
        assert row.evaluate("el => el.matches('.error')") == (win["yes"] != win["found"])
        assert bool(row.locator(".weak").count()) == win["weak"]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def exercise(page, data, width):
    cases, images = data["cases"], data["images"]
    panel = {(c["id"], c["job"]): c for c in cases}
    wins = [c for c in cases if c["repair"]["s"] > c["standard"]["s"]]
    initial = next(
        iter(wins), next((c for c in cases if c["repair"]["s"] > c["base"]["s"]), cases[0])
    )
    check_case(page, initial, "repair", images)
    check_table(page, cases)
    if width == 1160:
        page.screenshot(path=ROOT / "example.png", full_page=True)
    if wins:
        page.click("#highlight")
        assert page.locator("#choice canvas").is_visible()
        assert page.locator("#choice canvas").evaluate("el => +el.dataset.pixels > 0")
        page.click("#highlight")
        assert page.locator("#choice img").is_visible()
    house = next(c["id"] for c in cases if c["id"] != initial["id"])
    page.select_option("#house", house)
    check_case(page, panel[house, initial["job"]], "repair", images)
    for job in ("flowers", "shutters", "caps"):
        page.select_option("#job", job)
        check_case(page, panel[house, job], "repair", images)
        for stage in STAGES:
            page.click(f'#stages [value="{stage}"]')
            check_case(page, panel[house, job], stage, images)
    for key, condition in {
        "gain": "c.repair.s>c.standard.s",
        "error": "c[stage].windows.some(w=>w.yes!==w.found)",
        "weak": "c[stage].windows.some(w=>w.weak)",
        "refusal": "c.repair.s<100 && c.repair.s===c.base.s",
    }.items():
        if page.locator(f'#filter option[value="{key}"]').is_disabled():
            continue
        page.select_option("#filter", key)
        page.wait_for_function(
            """() => {
                const stage = document.querySelector('#stages [aria-pressed=true]').value;
                const c = cases.find(c=>c.id === get('house').value && c.job === get('job').value);
                return get('link').hash === location.hash && """
            + condition
            + ";}"
        )
        key_pair = page.input_value("#house"), page.input_value("#job")
        selected = page.locator("#stages [aria-pressed=true]").get_attribute("value")
        check_case(page, panel[key_pair], selected, images)
    page.select_option("#filter", "all")
    page.evaluate("hash=>location.hash=hash", f"#{initial['id']}/{initial['job']}/standard")
    check_case(page, initial, "standard", images)
    page.reload()
    check_case(page, initial, "standard", images)
    pairs = json.loads((ROOT / "change.json").read_text())["test"]["pairs"]
    alarm = next((r for r in pairs if r["net"][1] != "same"), None)
    if alarm:
        case = panel[alarm["id"], alarm["job"]]
        stage = alarm["kind"]
        page.evaluate("hash=>location.hash=hash", f"#{alarm['id']}/{alarm['job']}/{stage}")
        check_case(page, case, stage, images)
        assert f"№ {alarm['opening'] + 1} — " in page.locator("#absent").inner_text()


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
    print("GF821 PLAYWRIGHT OK")
