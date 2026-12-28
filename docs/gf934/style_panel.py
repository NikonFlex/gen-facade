"""Рендерим панели стен CAD в Chromium, без штампа и имени метода."""

import base64
import csv
import hashlib
import json
import random
from pathlib import Path

from archive import OUT, write_csv
from playwright.sync_api import sync_playwright


def photo(page, number, method):
    svg = (OUT / "preview" / f"{number}-{method}.svg").resolve()
    page.goto(svg.as_uri())
    page.evaluate("""() => {
        const root = document.documentElement;
        root.querySelector('[data-element-id="panel:sheet"]').remove();
        root.setAttribute("width", "1680");
        root.setAttribute("height", "1000");
        root.setAttribute("viewBox", "0 0 420 250");
    }""")
    return page.screenshot()


def design(names):
    rng = random.Random(935)  # noqa: S311
    rng.shuffle(names)
    order = ["full", "bare"] * 12
    rng.shuffle(order)
    rows = []
    for i, (n, side) in enumerate(zip(names, order, strict=True), 1):
        right = "bare" if side == "full" else "full"
        rows.append(dict(pair=i, house=n, a=side, b=right, repeat=0))
    for index in (1, 7):
        row = rows[index]
        rows.append(
            dict(pair=len(rows) + 1, house=row["house"], a=row["b"], b=row["a"], repeat=row["pair"])
        )
    return rows


def pictures(rows):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1680, "height": 1000})
        images = {}
        for row in rows:
            if row["repeat"]:
                continue
            n = row["house"]
            for method in ("full", "bare"):
                images[n, method] = photo(page, n, method)
            print(n, "identical" if images[n, "full"] == images[n, "bare"] else "different")
        return images


def make_forms(rows, labels, images):
    template = Path(__file__).with_name("form.html").read_text()
    title = "Какой фасад точнее передаёт указанный стиль? Сравните видимые архитектурные признаки."
    template = template.replace("Сравнение фасадов", "Архитектурный стиль")
    template = template.replace(
        "<p>Какой вариант удачнее по пропорциям и ритму проёмов? Сравните все стороны дома.",
        '<p><b id="style"></b> · ' + title,
    )
    template = template.replace(
        "function draw(){", "function draw(){el('style').textContent=data.styles[current];"
    )
    keys = {k: hashlib.sha256(v).hexdigest()[:20] for k, v in images.items()}
    photos = {keys[k]: base64.b64encode(v).decode("ascii") for k, v in images.items()}
    for form, order in (("C", "ab"), ("D", "ba")):
        pairs = [[keys[row["house"], row[s]] for s in order] for row in rows]
        styles = [labels[row["house"]] for row in rows]
        data = json.dumps(dict(form=form, pairs=pairs, photos=photos, styles=styles))
        (OUT / f"form-{form}.html").write_text(template.replace("/*DATA*/null", data))


if __name__ == "__main__":
    with (OUT / "profiles.csv").open() as stream:
        labels = {row["profile"]: row["name"] for row in csv.DictReader(stream)}
    schedule = design(list(labels))
    write_csv("private-style.csv", schedule)
    make_forms(schedule, labels, pictures(schedule))
