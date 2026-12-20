# Повтор измерений по объёму и отделке

[проверено] Коммит 4c930ba, Python 3.12 с зависимостями репозитория. Из корня проекта в активированном окружении. Для шага с образцами нужен каталог исходных PDF строим.дом.рф. Указать путь к нему вместо data/stroim, если он вынесен из рабочего дерева. В этой сессии использован ../gen-facade/data/stroim. Вывод — в tmp/781/volume, перезаписываются одноимённые таблицы результатов. До импорта sys расчёт не требует PDF.

Пустые измерения обозначены NA. В volume.tsv aspect — длинная сторона габарита к короткой, fill — площадь контура к габаритной, relative_height — высота карниза к короткой стороне. roof_gap и unified — признаки расхождения и единой крыши. part_roofs и porch_covers — количества, front_cover — признак покрытия на стороне 0. samples — количество исходных полигонов для цвета крыши. share, front и rest — доли второй отделки в доме, на стороне 0 и остальных стенах. В finish.tsv площади в м². В hip.tsv поля delta1 и delta2 соответствуют отдельным страницам.

```bash
python3 - data/stroim <<'PY'
from genfacade import config
from genfacade.datasets import manual
from tools import dev_targets
from collections import Counter

cfg = config.load()
homes = list(dev_targets.from_markup(cfg))
dev_targets.check_inputs(homes)
marks = [manual.read(cfg.data.manual.paths.markup_dir / "stroim" / f"{h.id}.toml") for h in homes]
from pathlib import Path
from statistics import median, quantiles
from shapely import Polygon, box, union_all
from csv import DictWriter

dest = Path("tmp/781/volume")
dest.mkdir(exist_ok=True, parents=True)


def write(name, rows):
    with (dest / name).open("w") as f:
        writer = DictWriter(f, fieldnames=rows[0], delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    k: ("NA" if v is None else round(v, 6) if isinstance(v, float) else v)
                    for k, v in row.items()
                }
            )


def lum(color):
    def linear(v):
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    return sum(
        linear(int(color[i : i + 2], 16) / 255) * c
        for i, c in zip([1, 3, 5], [0.2126, 0.7152, 0.0722])
    )


def contrast(m, role):
    if role in m.colors and "main" in m.colors:
        return lum(m.colors[role]) - lum(m.colors["main"])


rows = []
walls = []
for home, m in zip(homes, marks, strict=True):
    s = home.sheet
    shape = Polygon(home.plan.outline)
    x, y, X, Y = shape.bounds
    a, b = sorted([X - x, Y - y])
    assert shape.is_valid and shape.area > 0
    faces = []
    for f in s.facades:
        wall = Polygon(f.silhouette)

        def zone(role):
            return union_all([Polygon(z.shape) for z in f.zones if z.role == role])

        holes = union_all(
            [
                box(e.x_m, e.y_m, e.x_m + e.w_m, e.y_m + e.h_m)
                for e in f.elements
                if e.cls in ("window", "door", "garage_door")
            ]
        )
        body = wall.difference(holes).difference(zone("plinth"))
        acc = zone("accent").intersection(body)
        assert body.area > 0 and acc.area <= body.area + 1e-8
        faces.append(
            dict(
                id=home.id,
                side=f.side.index,
                wall_net=body.area,
                accent_net=acc.area,
                share=acc.area / body.area,
                porch=int(any(p.side == f.side.index for p in m.porch_roofs)),
                doors=sum(e.cls == "door" for e in f.elements),
            )
        )
    walls.extend(faces)
    front = next(r for r in faces if r["side"] == 0)
    rest = [r for r in faces if r["side"] != 0]

    def share(items):
        return sum(r["accent_net"] for r in items) / sum(r["wall_net"] for r in items)

    sample = manual.palette_roles(m)
    rows.append(
        dict(
            id=home.id,
            split=home.split.value,
            sides=len(faces),
            floors=s.spec.floors,
            short_m=a,
            long_m=b,
            aspect=b / a,
            area_m2=shape.area,
            fill=shape.area / (a * b),
            eaves_m=s.spec.eaves_m,
            relative_height=s.spec.eaves_m / a,
            roof=str(m.roof_kind),
            pitch=m.pitch_deg,
            overhang=m.overhang_m if m.overhang_by == "drawing" else None,
            roof_gap=int(bool(m.roof_gaps)),
            part_roofs=len(m.part_roofs),
            unified=int(m.roof_unified),
            porch_covers=len(m.porch_roofs),
            front_cover=front["porch"],
            main=m.material,
            roof_material=m.roof_material,
            accent=sample.get("accent"),
            accent_sides=sum(r["accent_net"] > 1e-8 for r in faces),
            share=share(faces),
            front=front["share"],
            rest=share(rest),
            main_rgb=m.colors.get("main"),
            roof_rgb=m.colors.get("roof"),
            accent_rgb=m.colors.get("accent"),
            roof_minus_main=contrast(m, "roof"),
            accent_minus_main=contrast(m, "accent"),
        )
    )
write("finish.tsv", walls)


def summary(group, key):
    v = [r[key] for r in group if r[key] is not None]
    return len(v), [round(x, 4) for x in quantiles(v, n=4, method="inclusive")] if len(v) > 1 else v


def sign(v):
    return Counter("zero" if abs(x) < 1e-8 else "minus" if x < 0 else "plus" for x in v)


for key in [
    "area_m2",
    "aspect",
    "relative_height",
    "eaves_m",
    "pitch",
    "overhang",
    "share",
    "roof_minus_main",
    "accent_minus_main",
]:
    print(key, summary(rows, key))
for key in ["roof_minus_main", "accent_minus_main"]:
    print(key, sign([r[key] for r in rows if r[key] != None]))
for roof in sorted(set(r["roof"] for r in rows)):
    a = [r for r in rows if r["roof"] == roof]
    print(
        roof,
        len(a),
        summary(a, "pitch"),
        summary(a, "overhang"),
        summary([r for r in a if not r["roof_gap"]], "pitch"),
    )
for group in [rows, [r for r in rows if r["sides"] == 4], [r for r in rows if r["sides"] > 4]]:
    print(
        "plan",
        len(group),
        Counter(r["roof"] for r in group),
        Counter(r["roof"] for r in group if not r["roof_gap"]),
        "cover,part,gap",
        *[sum(bool(r[k]) for r in group) for k in ("porch_covers", "part_roofs", "roof_gap")],
        "fill",
        summary(group, "fill"),
    )
print(
    "pairs",
    Counter((r["main"], r["roof_material"]) for r in rows if r["roof_material"]).most_common(5),
)
print("covers", Counter(r["porch_covers"] for r in rows), sum(r["front_cover"] for r in rows))
print("accents", Counter(r["accent_sides"] for r in rows), Counter(r["accent"] for r in rows))
active = [r for r in rows if r["share"] > 1e-8]
for group in [
    active,
    [r for r in active if r["sides"] == 4],
    [r for r in active if r["id"] not in ("st-52790", "st-54617", "st-53922")],
]:
    print(
        "accent",
        summary(group, "share"),
        summary(group, "front"),
        summary(group, "rest"),
        sign([r["front"] - r["rest"] for r in group]),
        sum(r["front"] > 1e-8 for r in group),
    )
print("accent only front", sum(r["rest"] < 1e-8 for r in active))
for r, m in zip(rows, marks, strict=True):
    r["samples"] = sum(len(e.roof) for e in m.sides)
write("volume.tsv", rows)
print(
    "coverage",
    Counter((r["roof"], bool(r["samples"]), r["roof_minus_main"] is not None) for r in rows),
)
print("material_missing", sum(r["roof_material"] is None for r in rows))
print("both RGB", sum(bool(r["main_rgb"] and r["roof_rgb"] and r["accent_rgb"]) for r in rows))
print("porch total", sum(r["porch_covers"] for r in rows))
print("by shape", Counter((r["sides"] > 4, bool(r["share"])) for r in rows))
print("by overhang", summary([r for r in rows if not r["roof_gap"]], "overhang"))
print("pitch", summary([r for r in rows if not r["roof_gap"]], "pitch"))
print(
    "color sensitivity",
    sign(
        [
            r["roof_minus_main"]
            for r in rows
            if r["roof_minus_main"] is not None and r["id"] not in ["st-42623", "st-102483"]
        ]
    ),
)
print("roof annotation", Counter((r["roof"], r["samples"] > 0) for r in rows))
print(
    "8x10",
    [
        (r["id"], r["roof"])
        for r in rows
        if r["sides"] == 4 and abs(r["short_m"] - 8) < 0.01 and abs(r["long_m"] - 10) < 0.01
    ],
)
print("main", Counter(r["main"] for r in rows))
print(
    "monochrome",
    [
        (r["id"], r["roof_rgb"])
        for r in rows
        if r["roof_minus_main"] != None
        and all(len(set(bytes.fromhex(r[k][1:]))) == 1 for k in ["main_rgb", "roof_rgb"])
    ],
)
import sys
import numpy as np
from csv import DictReader

sys.path.insert(0, "tools")
from markup_colors import median_color, page_rgb

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/stroim")
with open("docs/ijs/volume/points.tsv") as f:
    points = {r["id"]: r for r in DictReader(f, delimiter="\t")}
assert set(points) == {r["id"] for r in rows if r["roof"] == "hip"}
pairs = []
for m in marks:
    if m.id not in points:
        continue
    r = points[m.id]
    colors = []
    for num in (1, 2):
        pic = page_rgb(str(root / m.pdf), num)
        x, y = int(r[f"x{num}"]), int(r[f"y{num}"])
        rect = tuple(round(a * pic.width / 360) for a in [x - 10, y - 4, x + 10, y + 4])
        assert rect[0] >= 0 and rect[1] >= 0 and rect[2] <= pic.width and rect[3] <= pic.height
        rgb = np.asarray(pic.crop(rect)).reshape(-1, 3)
        colors.append(median_color(rgb, cfg.data.manual))
    a, b = colors
    wall = m.colors.get("main")
    ok = bool(a and b and wall and r["visual"] == "fill")
    diff = round(lum(a) - lum(wall), 6) if ok else None
    diff2 = round(lum(b) - lum(wall), 6) if ok else None
    pairs.append(
        dict(id=m.id, mode=r["visual"], main=wall, first=a, second=b, delta1=diff, delta2=diff2)
    )
write("hip.tsv", pairs)
valid = [p for p in pairs if p["delta1"] is not None]
print(
    "hip",
    Counter(p["mode"] for p in pairs),
    len(valid),
    sign([p["delta1"] for p in valid]),
    sign([p["delta2"] for p in valid]),
)
print("consistent", sum(p["delta1"] * p["delta2"] > 0 for p in valid))
PY
```
