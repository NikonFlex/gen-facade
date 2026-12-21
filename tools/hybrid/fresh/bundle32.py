"""Export and replay local synthetic examples from the GenFacade 3.1 studio (gf#854)."""

import argparse
import hashlib
import json
import re
import struct
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote

from defusedxml import ElementTree

from genfacade.plan import genplan_svg
from genfacade.schema import Source, signed_area
from tools.hybrid.fresh.bundle32_sides import annotations

# Take geometry from the selected pool input, independently of the active studio scene.
# plans26 receives front only for different upper storeys. Ordinary plans start at y=0.
DRAW = """async ([lib, input]) => {
 const {generate, sheet, elevation21} = await import('gf-core');
 const {plans26} = await import('gf-storeys26');
 const {check31} = await import('gf-check31');
 const h = generate(lib, input);
 const {content, y} = plans26({...h, extent:{front:0,...h.extent}});
 const plan = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ' +
              (h.extent.width+1)+' '+y+'">'+content+'</svg>';
 return {house:JSON.stringify(h), checks:check31(h), plan, sheet:sheet(h),
         elevations:h.walls.map(w=>elevation21(h,w))};
}"""


def candidate(site, row):
    style = row["style"]
    if type(style) is not int or not row["href"].startswith("../#gf25="):
        raise ValueError("Нужна ссылка на проект 2.5 и номер профиля")
    project = json.loads(unquote(row["href"].removeprefix("../#gf25=")))
    data = json.loads((site / "pools" / f"free-{style}.json").read_text())
    matches = [
        item
        for item in data["pool"]
        if item["project"] == project
        and item["garden"] == row["garden"]
        and row.get("attempt", item["id"]) == item["id"]
    ]
    if len(matches) != 1 or data["options"]["style"] != style or data["options"]["mode"] != "free":
        raise ValueError(f"{row['id']} · не найден единственный кандидат в пуле 3.1")
    return matches[0]


def check_geometry(actual, reference):
    if actual != reference:
        raise ValueError("Изменена геометрия или данные дома относительно кандидата")


def view_digest(binary, view):
    offset, size = view.get("byteOffset", 0), view["byteLength"]
    if offset < 0 or size <= 0 or offset + size > len(binary):
        raise ValueError("Данные GLB выходят за границу буфера")
    return digest(binary[offset : offset + size])


def model_info(data):
    if len(data) < 28 or struct.unpack_from("<4sII", data) != (b"glTF", 2, len(data)):
        raise ValueError("Некорректный заголовок GLB")
    size, kind = struct.unpack_from("<I4s", data, 12)
    if kind != b"JSON" or size + 28 > len(data):
        raise ValueError("Повреждён JSON GLB")
    doc = json.loads(data[20 : 20 + size])
    length, kind = struct.unpack_from("<I4s", data, 20 + size)
    binary = data[28 + size :]
    if kind != b"BIN\0" or length != len(binary) or not doc.get("meshes") or not doc.get("scenes"):
        raise ValueError("Нет полных данных сцены GLB")
    # Texture encoders can finish in any order. Bind each image to its bytes instead
    # of comparing transient buffer indices, keeping geometry, materials and nodes.
    views = doc["bufferViews"]
    for image in doc.get("images", []):
        index = image.pop("bufferView")
        image["sha256"] = view_digest(binary, views[index])
        views[index] = None
    for view in filter(None, views):
        view["sha256"] = view_digest(binary, view)
    return {"meshes": len(doc["meshes"]), "scene_sha256": digest(encoded(doc))}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()


def download(page, button):
    with page.expect_download() as request:
        page.locator("#" + button).evaluate("e => e.click()")
    return request.value.path().read_bytes()


def description(row, lib, params):
    material = params["material"]
    finish = lib["materials"][material].get("title") or lib["materialNames"][material]
    return (
        f"Дом в стиле «{row['label']}». Этажей — {params['floors']}, "
        f"высота этажа — {params['level']} м. "
        f"План «{lib['plans'][params['plan']]['name']}», "
        f"основной объём {params['width']} × {params['depth']} м. "
        f"Крыша — {lib['roofs'][params['roof']].lower()}, "
        f"отделка — {finish.lower()}. Сад «{row['garden']}».\n"
    ).encode()


def svg_files(drawings, sheet, house):
    if sheet.decode() != drawings["sheet"]:
        raise ValueError("Лист не совпал с кандидатом")
    files = {"sheet.svg": sheet, "plan.svg": drawings["plan"].encode()}
    for wall, svg in zip(house["walls"], drawings["elevations"], strict=True):
        files[f"wall-{wall['index']}.svg"] = svg.encode()
    for name, data in files.items():
        root = ElementTree.fromstring(data)
        if root.tag != "{http://www.w3.org/2000/svg}svg" or re.search(
            rb"NaN|Infinity|undefined", data
        ):
            raise ValueError(f"Некорректный SVG {name}")
    plan = ElementTree.fromstring(files["plan.svg"])
    if (
        len(plan.findall(".//*[@data-plan26]")) != len(house["storeys"])
        or len(plan.findall(".//*[@data-opening26]")) != drawings["checks"]["openings"]
    ):
        raise ValueError("Неполный план")
    return files


def genplan_probe(data):
    try:
        genplan_svg.parse(data.decode())
    except genplan_svg.PlanError as exc:
        return {"parsed": False, "reason": str(exc)}
    return {"parsed": True}


def studio(page, lib, item):
    project = item["project"]
    drawings = page.evaluate(DRAW, [lib, project["input"]])
    checks = drawings["checks"]
    if any(value != item[key] for key, value in checks.items()):
        raise ValueError("Проверка check31 разошлась с пулом")
    raw = download(page, "json")
    house = json.loads(raw)
    check_geometry(house, json.loads(drawings["house"]))
    params = download(page, "save25")
    if json.loads(params) != {**project, "input": house["c"]}:
        raise ValueError("Изменены параметры проекта")
    files = svg_files(drawings, download(page, "svg"), house)
    files.update({"parameters.json": params, "house.json": raw})
    return files, house, checks


def render(page, site, row, item):
    from tools.hybrid.fresh.preview30 import open_project

    open_project(page, site, row)
    lib = json.loads((site / "catalog.json").read_text())
    files, house, checks = studio(page, lib, item)
    levels = annotations(house)
    files.update(
        {
            "sides.json": encoded(levels),
            "description.txt": description(row, lib, house["c"]),
            "scene.glb": download(page, "glb"),
        }
    )
    checks.update(model_info(files["scene.glb"]))
    checks.update(
        genplan=genplan_probe(files["plan.svg"]),
        walls=len(house["walls"]),
        floors=len(levels),
        signed_areas=[signed_area(s["outline"]) for s in levels],
    )
    return files, checks


def bundle(page, site, row, rows):
    item = candidate(site, row)
    files, checks = render(page, site, row, item)
    pool = site / "pools" / f"free-{row['style']}.json"
    provenance = {
        "source": Source.SYNTHETIC,
        "row": row,
        "attempt": item["id"],
        "candidate": item,
        "options": json.loads(pool.read_text())["options"],
        "sha256": {
            p.name: digest(p.read_bytes())
            for p in (rows, pool, site / "index.html", site / "catalog.json")
        },
    }
    files["selection.json"] = encoded(provenance)
    checks["sha256"] = {name: digest(data) for name, data in files.items()}
    files["checks.json"] = encoded(checks)
    return files


def verify(folder, files):
    if {p.name for p in folder.iterdir()} != files.keys():
        raise ValueError(f"{folder} · изменён состав комплекта")
    stored = (folder / "scene.glb").read_bytes()
    checks = json.loads(files["checks.json"])
    if model_info(stored) != model_info(files["scene.glb"]):
        raise ValueError(f"{folder} · изменена сцена GLB")
    checks["sha256"]["scene.glb"] = digest(stored)
    expected = files | {"scene.glb": stored, "checks.json": encoded(checks)}
    for name, data in expected.items():
        if (folder / name).read_bytes() != data:
            raise ValueError(f"{folder} · изменён {name}")


def process(page, args, rows, key):
    matches = [r for r in json.loads(rows.read_text()) if r["id"] == key]
    if len(matches) != 1 or not re.fullmatch(r"[\w-]+", key):
        raise ValueError(f"Нужен уникальный идентификатор проекта · {key}")
    row = matches[0]
    if args.rows and type(row.get("attempt")) is not int:
        raise ValueError("Для своих строк нужен числовой attempt")
    target = args.out / key
    if not args.check and target.exists():
        raise FileExistsError(f"{target} уже есть, для проверки добавьте --check")
    files = bundle(page, args.site, row, rows)
    if args.check:
        verify(target, files)
    else:
        with TemporaryDirectory(dir=args.out) as temp:
            for name, data in files.items():
                (Path(temp) / name).write_bytes(data)
            verify(Path(temp), files)
            Path(temp).rename(target)
    print(key, "OK", len(files), flush=True)


def main():
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("ids", nargs="+")
    parser.add_argument("--rows", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    args.site = args.site.resolve()
    rows = args.rows or args.site / "gallery" / "projects.json"
    if not args.check:
        args.out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--enable-unsafe-swiftshader"])
        # A tie can send the exact same fragment twice. Do not rely on hashchange.
        for key in args.ids:
            with closing(browser.new_page(viewport={"width": 1150, "height": 750})) as page:
                page.set_default_timeout(90000)
                process(page, args, rows, key)
        browser.close()


if __name__ == "__main__":
    main()
