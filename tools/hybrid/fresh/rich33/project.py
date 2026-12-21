"""Два воспроизводимых проекта студии 3.1 из одной карточки, gf#855."""

import base64
import json
from contextlib import closing
from urllib.parse import quote

from genfacade.plan.preprocess import ENTRANCE_WIDTH_M
from genfacade.schema import EPS
from genfacade.train import tokens
from tools.hybrid.fresh import bridge32_probe, bundle32, transfer32
from tools.hybrid.fresh.format33 import wire
from tools.hybrid.fresh.pilot33.check import require

KEY = "a1-1"


def align(obj):
    # Целые шаги для левой грани. Ось окна может попадать на половину шага.
    width = ENTRANCE_WIDTH_M if obj["kind"] == "entry" else obj["width"]
    x = round((obj["u"] - width / 2) * 20)
    n = round(width * 20)
    return dict(
        obj,
        width=n / 20,
        u=(2 * x + n) / 40,
        b=round(obj["b"] * 20) / 20,
        t=round(obj["t"] * 20) / 20,
    )


def layout(original, cfg):
    require(cfg.tokens.grid_m == 0.05, "token_grid")
    fixed = [[align(o) for o in w["openings"]] for w in original["walls"]]
    windows = [o for row in fixed for o in row if o["kind"] == "window"]
    boxes = [bridge32_probe._element(i, o, 0) for i, o in enumerate(windows)]
    sizes = tokens.window_sizes(boxes, cfg)
    for o, box in zip(windows, boxes, strict=True):
        w, h = sizes[tokens.nearest(tokens._size(box, cfg.tokens), sizes)]
        o.update(
            width=w / 20, u=(2 * round(box.x_m * 20) + w) / 40, t=(round(o["b"] * 20) + h) / 20
        )
    return fixed


def details(house, checks):
    applied = list(
        dict.fromkeys(r["id"] for r in house["decor"]["log"] if r["status"] == "applied")
    )
    requested = house["c"]["decor"]["items"]
    require(applied == checks["applied"], "applied")
    require([i for i in requested if i not in applied] == checks["skipped"], "skipped")
    require(set(applied) <= set(requested), "unknown_detail")


def actual(house):
    """Фактические прямоугольники в координатах студии от чистого пола."""
    parts = house["decor"]["parts"]
    cuts = [p for p in parts if "cut" in p]
    index = {(p["wall"], p["opening"]): p for p in cuts}
    require(len(index) == len(cuts), "duplicate_cut")
    rows = []
    for wall in house["walls"]:
        w = wall["index"]
        items = house["metrics"]["details"][w]["items"]
        for i, (o, item) in enumerate(zip(wall["openings"], items, strict=True)):
            el = bridge32_probe._element(i, o, 0)
            frame = None
            if cut := index.pop((w, i), None):
                require(cut["id"] == 30 and o["kind"] == "window", "unsupported_cut")
                bridge32_probe._cut(el, cut["cut"], 0)
                panes = [
                    p["points"]
                    for p in parts
                    if p.get("glass") and p["wall"] == w and p.get("opening") == i and p["id"] == 30
                ]
                frame = transfer32.frame(
                    [{"x": min(x for x, _ in ps), "y": min(y for _, y in ps)} for ps in panes]
                )
            elif o["kind"] == "window":
                frame = transfer32.frame(item["cells"])
            rows.append(
                dict(
                    wall=w,
                    index=i,
                    kind=o["kind"],
                    left=el.x_m,
                    width=el.w_m,
                    bottom=el.y_m,
                    top=el.y_m + el.h_m,
                    frame=[frame.cols, frame.rows] if frame else None,
                )
            )
    require(not index, "missing_cut")
    return rows


def compare(original, variant):
    walls = [w["openings"] for w in variant["walls"]]
    require(walls == variant["c"]["fixed"], "fixed")
    require(variant["c"] == original["c"] | {"fixed": walls}, "other_changes")
    rows = []
    for a, b in zip(actual(original), actual(variant), strict=True):
        require(all(a[k] == b[k] for k in ("wall", "index", "kind")), "opening_identity")
        diff = {k: b[k] - a[k] for k in ("left", "width", "bottom", "top")}
        for key in diff:
            require(abs(b[key] * 20 - round(b[key] * 20)) <= EPS, "grid")
        rows.append(dict(original=a, variant=b, delta_m=diff))
    return rows


def _render(browser, site, row, item, folder):
    from tools.hybrid.fresh.preview30 import PRESERVE

    with closing(browser.new_page(viewport={"width": 1150, "height": 750})) as page:
        page.set_default_timeout(90000)
        page.add_init_script(PRESERVE)
        files, checks = bundle32.render(page, site, row, item)
        house = json.loads(files["house.json"])
        yard = page.evaluate(
            """async ([h,params])=>{
            const {garden25}=await import("gf-project25");
            if(params.garden==="auto")throw Error("Нужен заданный сад");
            const g=garden25(h,params,{style:Number(document.querySelector("#style25").value)});
            return g.rows[g.index].plan;
        }""",
            [house, item["project"]["yard"]],
        )
        require(yard["route"] and yard["items"], "yard")
        files["yard.json"] = bundle32.encoded(yard)
        for key, button in (("view", None), ("rear", "back"), ("yard", "whole25")):
            if button:
                page.locator("#" + button).evaluate("e => e.click()")
                page.evaluate(
                    "()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))"
                )
            preview = page.locator("#stage canvas").evaluate("e=>e.toDataURL('image/webp',.94)")
            files[key + ".webp"] = base64.b64decode(preview.split(",")[1])
            require(len(files[key + ".webp"]) > 5000, "preview")
        require(len({files[k + ".webp"] for k in ("view", "rear", "yard")}) == 3, "camera")
    details(house, checks)
    folder.mkdir()
    for name, content in files.items():
        if name != "description.txt":  # Имя сада и профиля не являются обучающим текстом.
            (folder / name).write_bytes(content)
    return house, {
        k: checks[k]
        for k in ("applied", "skipped", "windows", "openings", "meshes", "scene_sha256")
    } | {
        "cuts": sum("cut" in p for p in house["decor"]["parts"]),
        "href": "studio/" + row["href"].removeprefix("../"),
    }


def build(site, root, cfg):
    from playwright.sync_api import sync_playwright

    rows = json.loads((site / "gallery/projects.json").read_bytes())
    row = rows[0]
    require(row["id"] == KEY, "gallery_order")
    item = bundle32.candidate(site, row)
    source = item["project"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--enable-unsafe-swiftshader"])
        original, info = _render(browser, site, row, item, root / "original")
        details(original, row)
        fixed = layout(original, cfg)
        project = source | {"input": source["input"] | {"fixed": fixed}}
        href = "../#gf25=" + quote(wire.json_text(project), safe="")
        with closing(browser.new_page()) as page:
            page.goto((site / "index.html").as_uri())
            lib = json.loads((site / "catalog.json").read_bytes())
            checks = page.evaluate(bundle32.DRAW, [lib, project["input"]])["checks"]
        variant, result = _render(
            browser, site, row | {"href": href}, checks | {"project": project}, root / "variant"
        )
        browser.close()
    require(info["cuts"] == 9 and result["cuts"] == 0, "unexpected_cut_count")
    require(info["openings"] == result["openings"] == 11, "opening_count")
    require(info["windows"] == result["windows"] == 9, "window_count")
    require(original["decks"] == variant["decks"] and bool(variant["decks"]), "deck")
    require(
        (root / "original/yard.json").read_bytes() == (root / "variant/yard.json").read_bytes(),
        "yard_geometry",
    )
    return original, variant, project, {"original": info, "variant": result}
