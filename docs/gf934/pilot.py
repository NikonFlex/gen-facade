"""Две зеркальные формы для пар на одних контрольных планах."""

import base64
import csv
import json
import random
import sys
from hashlib import sha256
from math import hypot
from pathlib import Path

from archive import OUT, read, write_csv
from playwright.sync_api import sync_playwright


def image(page, plan):
    wings = plan["wings"]
    height = wings[0]["eave_height_m"]
    lengths = [
        hypot(w["start"]["x"] - w["end"]["x"], w["start"]["y"] - w["end"]["y"])
        for w in plan["walls"]
    ]
    scale = min(510 / max(lengths), 242 / height)
    pitch = height * scale + 85
    h = round(pitch * ((len(lengths) + 1) // 2) + 25)
    svg = [f'<svg width="1200" height="{h}" xmlns="http://www.w3.org/2000/svg">']
    for i, (w, length) in enumerate(zip(plan["walls"], lengths, strict=True)):
        x = 300 + 600 * (i % 2) - length * scale / 2
        y = 60 + pitch * (i // 2)
        svg.append(
            f'<g transform="translate({x} {y})"><text y="-15" font-family="sans-serif" '
            f'font-size="21" fill="#466068">{i + 1:02d} · {length:.2f} м</text>'
            f'<g transform="scale({scale})">'
        )
        svg.append(
            f'<rect width="{length}" height="{height}" fill="#f3efe6" '
            'stroke="#64727a" stroke-width=".04"/>'
        )
        for o in plan["openings"]:
            if o["wall_id"] != w["wall_id"]:
                continue
            color = "#856d59" if o["is_main_entrance"] else "#b1d1da"
            svg.append(
                f'<rect x="{o["offset_m"]}" y="{height - o["sill_m"] - o["height_m"]}" '
                f'width="{o["width_m"]}" height="{o["height_m"]}" fill="{color}" '
                'stroke="#2b4853" stroke-width=".055"/>'
            )
        svg.append("</g></g>")
    page.set_content("<style>body{margin:0}</style>" + "".join(svg) + "</svg>")
    return page.locator("svg").screenshot()


def main():
    directory = OUT / "fit-934"
    with (directory / "compare.csv").open() as stream:
        success = {(r["id"], r["arm"]) for r in csv.DictReader(stream) if r["sheet"] == "1"}
    keys = sorted(k for k, a in success if a == "prior" and (k, "rest") in success)
    panel(directory, keys, "prior", "rest", "EF", "search")


def panel(directory, keys, baseline, target, forms, key):
    rng = random.Random(934)  # noqa: S311
    rng.shuffle(keys)
    sides = ([baseline, target] * len(keys))[: len(keys)]
    rng.shuffle(sides)
    rows = []
    pictures = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1200, "height": 1800})
        for k, a in zip(keys, sides, strict=True):
            for method in (baseline, target):
                pictures[k, method] = image(page, read(directory / f"{k}-{method}.json"))
            if pictures[k, baseline] != pictures[k, target]:
                b = target if a == baseline else baseline
                rows.append(dict(pair=len(rows) + 1, house=k, a=a, b=b, repeat=0))
        for first in rows[1:3]:
            rows.append(
                dict(
                    pair=len(rows) + 1,
                    house=first["house"],
                    a=first["b"],
                    b=first["a"],
                    repeat=first["pair"],
                )
            )
        write_csv(f"private-{key}.csv", rows)
        template = Path(__file__).with_name("form.html").read_text()
        ids = {k: sha256(v).hexdigest()[:20] for k, v in pictures.items()}
        photos = {ids[k]: base64.b64encode(v).decode("ascii") for k, v in pictures.items()}
        for form, order in ((forms[0], "ab"), (forms[1], "ba")):
            pairs = [[ids[r["house"], r[s]] for s in order] for r in rows]
            body = json.dumps(dict(form=form, pairs=pairs, photos=photos))
            path = OUT / f"form-{form}.html"
            path.write_text(template.replace("/*DATA*/null", body))
            page.goto(path.resolve().as_uri())
            page.wait_for_function("document.querySelector('#left').naturalWidth===1200")
            page.screenshot(
                path=f"tmp/pilot-{form}.png", clip=dict(x=0, y=0, width=1200, height=800)
            )
        browser.close()
        print(len(keys), len(rows))


if __name__ == "__main__":
    if sys.argv[1:] == ["GH"]:
        folder = OUT / "v2-934"
        with (folder / "control.csv").open() as stream:
            kept = {
                (r["id"], r["method"])
                for r in csv.DictReader(stream)
                if r["sheet"] == "1" and r["axes"] == "mlp"
            }
        names = sorted(k for k, a in kept if a == "prior" and (k, "mask") in kept)
        panel(folder, names, "mlp-prior", "mlp-mask", "GH", "adaptive")
    else:
        main()
