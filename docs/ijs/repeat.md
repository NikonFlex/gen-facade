# Повтор измерений dev82

[проверено] [Результаты](pilot.md) на коммите `4c930ba636c64595d09418e3643daa7db1e3c654`, CPython 3.12.3, с установленными зависимостями проекта. Запуск из корня репозитория. Программа читает список dev и TOML, не записывает данные и не вызывает модель.

Первые строки перечисляют спорные входы. Для каждой группы сначала идут размер группы и число окон, затем частоты и сводки. У сводок поля идут в порядке «имя, число проектов, медиана, отрицательные, нулевые, положительные». У largest важна медиана. Группа single — одноэтажные, before — сборка без pilot_corrections.

```bash
python3 - <<'PY'
from collections import Counter
from itertools import combinations
from math import log
from random import Random
from statistics import mean, median
from genfacade import config
from genfacade.datasets import manual
from genfacade.schema import DOOR_OPENING_KINDS
from tools import dev_targets

def measurements(sheet):
    windows = [(f.side.index, f.side.length_m, e) for f in sheet.facades
               for e in f.elements if e.cls == "window"]
    faces = [i for i, _, _ in windows]
    areas = sorted(e.w_m * e.h_m for _, _, e in windows)
    result = dict(n=len(areas), sides=len(set(faces)), single=sheet.spec.floors == 1)
    result["positions"] = bool(areas) and all(0 <= e.x_m + e.w_m / 2 <= width
                                               for _, width, e in windows)
    if len(areas) > 1:
        result["largest"] = areas[-1] / median(areas[:-1])
    within, across = [], []
    for (i, _, a), (j, _, b) in combinations(windows, 2):
        if a.floor is None or a.floor != b.floor:
            continue
        dw, dh = log(a.w_m / b.w_m), log(a.h_m / b.h_m)
        pair = (abs(dw) + abs(dh), abs(dw - dh),
                float(max(abs(dw), abs(dh)) > log(1.05)))
        (within if i == j else across).append(pair)
    if within and across:
        for index, name in enumerate(("size", "shape", "tol")):
            result[name] = (mean(p[index] for p in within) -
                            mean(p[index] for p in across))
    return result, windows

def permutation(windows, name):
    labels = [i for i, _, _ in windows]
    distances = [[abs(log(a.w_m / b.w_m)) + abs(log(a.h_m / b.h_m))
                  for _, _, b in windows] for _, _, a in windows]
    def nearest(sides):
        return median(min(d for d, j in zip(line, sides) if j != i)
                      for i, line in zip(sides, distances))
    rng = Random("gf781/" + name)
    control = median(nearest(rng.sample(labels, len(labels))) for _ in range(999))
    return nearest(labels) - control

cfg = config.load()
homes = list(dev_targets.from_markup(cfg))
dev_targets.check_inputs(homes)
rows = []
for home in homes:
    marks = manual.read(cfg.data.manual.paths.markup_dir / "stroim" / f"{home.id}.toml")
    row, windows = measurements(home.sheet)
    row["split"] = home.split.value
    if row["sides"] > 1:
        row["shuffle"] = permutation(windows, home.id)
    raw, _ = manual.house(marks, cfg.data.manual)
    row["before"] = measurements(raw.sheet)[0].get("size")
    walls = home.sheet.facades
    front = next(f for f in walls if f.side.index == 0)
    doors = [(e.cls.value, round(e.x_m, 3), round(e.w_m, 3)) for e in front.elements
             if e.floor == 1 and e.cls in ("door", "garage_door")]
    plan = [(o.kind.value, round(o.x_m, 3), round(o.width_m, 3))
            for o in front.side.openings if o.kind in DOOR_OPENING_KINDS]
    row["candidates"] = len(plan)
    if len(doors) != 1 or doors[0][0] != "door" or len(plan) != 1:
        print(home.id, doors, plan)
    for name in ("porch", "canopy", "garage_door"):
        row[name] = any(e.cls == name for f in walls for e in f.elements)
    row["porch_roof"] = bool(marks.porch_roofs)
    for role in ("main", "roof", "accent"):
        row[role] = {"main", role} <= set(marks.colors)
    rows.append(row)

for group in ("train", "val", "all", "single"):
    part = [r for r in rows if group == "all" or r["split"] == group
            or (group == "single" and r["single"])]
    print(group, len(part), sum(r["n"] for r in part))
    for key in ("candidates", "sides", "main", "roof", "accent", "positions",
                "porch", "canopy", "garage_door", "porch_roof"):
        print(key, dict(Counter(r[key] for r in part)))
    for key in ("size", "shape", "tol", "shuffle", "before", "largest"):
        v = [r[key] for r in part if r.get(key) is not None]
        print(key, len(v), round(median(v), 5), sum(x < -1e-10 for x in v),
              sum(abs(x) <= 1e-10 for x in v), sum(x > 1e-10 for x in v))
PY
```
