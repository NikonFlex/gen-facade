# Повтор анализа композиции

[проверено] Из корня проекта на 4c930ba, Python 3.12 с зависимостями репозитория и Shapely 2.2.0. Входы — dev82 и три TSV с зарубежными измерениями из docs/ijs. Расчёт записывает четыре производные таблицы в tmp/781/observations, перезаписывая только одноимённые результаты. Сравнить с копиями в docs/ijs/composition. NA означает отсутствие измерения, индексы сторон начинаются с нуля. Доли хранятся от единицы, длины в метрах кроме явно обозначенных величин. Квартили рассчитаны до округления.

В houses.tsv поля head и sill относятся к верху и низу, mad — медианное абсолютное отклонение, range — размах. pitch и gap — шаг и простенок, cv делит стандартное отклонение на среднее, sd — на ширину стены. paired_cv использует только допустимые простенки. axis и unmatched — смещение и непарная доля. iou_all включает двери и ворота, iou_multi — окна при наличии хотя бы двух. share, gable и uncut — три варианта доли окон, spread — разность крайних значений. В walls.tsv gable_wall_m2 включает стену целиком. В rows.tsv и axes.tsv запятая разделяет последовательные значения.

```bash
python3 - <<'PY'
from collections import Counter, defaultdict
from itertools import combinations, pairwise
from statistics import median, quantiles, pstdev, mean
from pathlib import Path
import csv
from shapely import Polygon, box, union_all
from shapely.affinity import scale
from genfacade import config, roof
from tools import dev_targets


def mirror(mask, width):
    reflected = scale(mask, xfact=-1, origin=(width / 2, 0))
    return mask.intersection(reflected).area / mask.union(reflected).area


def axes(a, b):
    a, b = sorted((sorted(a), sorted(b)), key=len)
    return min(
        ([abs(x - y) for x, y in zip(a, subset)] for subset in combinations(b, len(a))), key=sum
    )


def rhythm(intervals):
    spans = sorted(intervals)
    pitch = [(c + d - a - b) / 2 for (a, b), (c, d) in pairwise(spans)]
    gaps = [c - b for (_, b), (c, _) in pairwise(spans)]
    return pitch, gaps


def cv(v):
    return pstdev(v) / mean(v)


def mad(v):
    return median(abs(x - median(v)) for x in v)


homes = list(dev_targets.from_markup(config.load()))
dev_targets.check_inputs(homes)
stats = defaultdict(list)
counts = Counter()
sequences = []
lines = []
walls = []
axis_rows = []
results = []
for home in homes:
    s = home.sheet
    vals = defaultdict(list)
    areas = [0.0] * 6
    for f, above in zip(s.facades, roof.sheet_gables(s), strict=True):
        w = f.side.length_m
        wall = Polygon(f.silhouette)
        whole = wall if above is None else wall.union(Polygon(above))
        counts["walls"] += 1
        windows = [e for e in f.elements if e.cls == "window"]
        counts["windows"] += len(windows)
        counts["blank_windows"] += int(not windows)

        def mask(cls):
            return union_all(
                [
                    box(e.x_m, e.y_m, e.x_m + e.w_m, e.y_m + e.h_m)
                    for e in f.elements
                    if e.cls in cls
                ]
            )

        m = mask(["window"])
        doors = mask(["door", "garage_door"])
        for i, v in enumerate(
            [wall, whole, m.intersection(wall), m.intersection(whole), doors.intersection(wall), m]
        ):
            areas[i] += v.area
        walls.append(
            [
                home.id,
                f.side.index,
                len(windows),
                len(f.runs),
                *[
                    round(z, 7)
                    for z in [
                        w,
                        wall.area,
                        whole.area,
                        m.intersection(wall).area,
                        m.intersection(whole).area,
                        doors.intersection(wall).area,
                        m.area,
                    ]
                ],
                round(mirror(m, w), 7) if not m.is_empty else "NA",
            ]
        )
        if not m.is_empty:
            vals["shape"].extend(e.w_m / e.h_m for e in windows)
        vals["aspect"].append(w * w / wall.area)
        vals["side_share"].append(m.intersection(wall).area / wall.area)
        if f.side.index == 0:
            vals["front_share"].append(m.intersection(wall).area / wall.area)
            vals["front_aspect"].append(w * w / wall.area)
            vals["front_windows"].append(len(windows))
            for key, geom in [("win", m), ("door", mask(["door"])), ("all", m.union(doors))]:
                if not geom.is_empty:
                    vals["iou_" + key].append(mirror(geom, w))
            if len(windows) >= 2:
                vals["iou_multi"].append(mirror(m, w))
        if len(f.runs) > 1:
            counts["multiple_runs"] += 1
            continue
        levels = f.runs[0].floors if f.runs else s.spec.floors
        by = defaultdict(list)
        for e in windows:
            if e.floor <= levels:
                by[e.floor].append(e)
            else:
                counts["above"] += 1
        for level, row in by.items():
            if len(row) >= 2:
                height = s.spec.floor_heights_m[level - 1]
                tops = [e.y_m + e.h_m for e in row]
                bottoms = [e.y_m for e in row]
                lines.append(
                    (
                        home.id,
                        f.side.index,
                        level,
                        len(row),
                        (max(tops) - min(tops)) / height,
                        (max(bottoms) - min(bottoms)) / height,
                    )
                )
                vals["head_mad"].append(mad(tops) / height)
                vals["sill_mad"].append(mad(bottoms) / height)
                vals["head_range"].append((max(tops) - min(tops)) / height)
                vals["sill_range"].append((max(bottoms) - min(bottoms)) / height)
            if len(row) >= 3:
                pitch, gaps = rhythm([(e.x_m, e.x_m + e.w_m) for e in row])
                sequences.append((home.id, f.side.index, level, pitch, gaps))
                vals["pitch_cv"].append(cv(pitch))
                if min(gaps) > 0:
                    vals["gap_cv"].append(cv(gaps))
                    vals["pitch_sd"].append(pstdev(pitch) / w)
                    vals["gap_sd"].append(pstdev(gaps) / w)
                    vals["paired_cv"].append(cv(pitch))
            if level + 1 in by:
                x, y = [[(e.x_m + e.w_m / 2) / w for e in group] for group in (row, by[level + 1])]
                dist = axes(x, y)
                axis_rows.append(
                    [
                        home.id,
                        f.side.index,
                        level,
                        len(x),
                        len(y),
                        ",".join(f"{z:.7f}" for z in dist),
                    ]
                )
                vals["axis"].append(mean(dist))
                vals["unmatched"].append(abs(len(x) - len(y)) / (len(x) + len(y)))
                counts["axes"] += len(dist)
                counts["close"] += sum(v <= 0.02 for v in dist)
                counts["unused"] += abs(len(x) - len(y))
                counts["matched_both"] += 2 * len(dist)
    a, b, c, d, e, t = areas
    for k, v in dict(
        share=c / a,
        gable=d / b,
        door_share=e / a,
        uncut=t / a,
        share_delta=d / b - c / a,
        spread=max(vals["side_share"]) - min(vals["side_share"]),
    ).items():
        vals[k].append(v)
    out = {k: median(v) for k, v in vals.items()}
    results.append((home.id, out))
    for k, v in out.items():
        stats[k].append(v)
        counts[k] += len(vals[k])
for key, values in stats.items():
    q = quantiles(values, n=4, method="inclusive")
    print(key, len(values), counts[key], *(round(x, 5) for x in q))
print("totals", {k: counts[k] for k in counts if k not in stats})
for key in ["iou_win", "iou_multi", "iou_door", "iou_all"]:
    print(key, Counter("zero" if x < 1e-8 else "high" if x >= 0.8 else "other" for x in stats[key]))
for a, b in [("head_range", "sill_range"), ("paired_cv", "gap_cv"), ("pitch_sd", "gap_sd")]:
    diff = [r[a] - r[b] for _, r in results if a in r and b in r]
    print(a, b, sum(x < -1e-8 for x in diff), sum(x > 1e-8 for x in diff), len(diff))
print("rows", Counter(len(p) + 1 for _, _, _, p, _ in sequences))
for eps in [1e-8, 0.01, 0.05]:
    print("range", eps, sum(x[-2] <= eps for x in lines), sum(x[-1] <= eps for x in lines))
print("pitch CV <=.1", sum(cv(p) <= 0.1 for _, _, _, p, _ in sequences))
print("delta >1pp", sum(abs(x) > 0.01 for x in stats["share_delta"]))


def save(name, header, rows):
    with (dest / name).open("w") as file:
        writer = csv.writer(file, delimiter="\t", lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


dest = Path("tmp/781/observations")
dest.mkdir(exist_ok=True, parents=True)
save(
    "walls.tsv",
    "id side windows runs length_m wall_m2 gable_wall_m2 win_in_wall_m2 win_in_gable_wall_m2 doors_m2 win_uncut_m2 iou_win".split(),
    walls,
)
save("axes.tsv", "id side lower_floor n_lower n_upper distances".split(), axis_rows)
keys = sorted(stats)
save(
    "houses.tsv",
    ["id", *keys],
    (
        [name, *[round(values[k], 7) if k in values else "NA" for k in keys]]
        for name, values in results
    ),
)
seq = {(i, s, l): (p, g) for i, s, l, p, g in sequences}
save(
    "rows.tsv",
    ["id", "side", "floor", "n", "head_range", "sill_range", "pitch_m", "gap_m"],
    (
        [
            *line[:4],
            round(line[4], 7),
            round(line[5], 7),
            *[",".join(f"{z:.5f}" for z in col) or "NA" for col in seq.get(line[:3], ([], []))],
        ]
        for line in lines
    ),
)


def read(name):
    with open("docs/ijs/" + name) as f:
        return list(csv.DictReader(f, delimiter="\t"))


us = read("world-windows.tsv")
for r in read("front-us.tsv"):
    name = r["project"]
    width, height = int(r["span_in"]), int(r["height_in"])
    items = [
        x for x in us if x["project"] == name and x["side"] == "front" and x["class"] == "window"
    ]
    left = list(map(int, r["left_in"].split(",")))
    rects = []
    for a, z in zip(left, items, strict=True):
        w, h = [round(float(z[k]) / 25.4, 6) for k in ("width_mm", "height_mm")]
        assert a >= 0 and a + w <= width and 0 < h <= height
        rects.append(box(a, 0, a + w, h))
    geom = union_all(rects)
    print(
        name,
        round(width / height, 4),
        round(geom.area / (width * height), 5),
        round(mirror(geom, width), 5),
    )
    if len(left) >= 3:
        print("pitch and gaps", rhythm([(x.bounds[0], x.bounds[2]) for x in rects]))

skr = read("skr.tsv")
for side in "WNES":
    levels = [
        [
            float(x["x_pt"]) + float(x["w_pt"]) / 2
            for x in skr
            if x["class"] == "window" and x["side"] == side and x["floor"] == l
        ]
        for l in "12"
    ]
    if all(levels):
        print(side, [round(d, 2) for d in axes(*levels)], abs(len(levels[0]) - len(levels[1])))
PY
```
