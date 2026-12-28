"""Граница представимости разметки и контроль влияния коррекции света."""

import csv
from math import hypot
from statistics import median

from compare import area
from dev import load, rows
from train import cases

from lume import data
from lume.data.study import calibrate
from lume.pipeline.study import compile_plan, project


def ceiling(c, refs):
    # Игнорируем взаимные ограничения, оставляем не более одного окна на ось.
    edges = {}
    for key, slot in c.slots.items():
        if slot.fixed:
            continue
        f = slot.frame
        edges[key] = set()
        for ok, shape in zip(slot.allowed, slot.pool, strict=True):
            if not ok:
                continue
            for i, ref in enumerate(refs):
                if ref.wall_id != f.wall_id:
                    continue
                op = ref.model_copy(
                    update=dict(
                        offset_m=f.center_m - shape.width_m / 2,
                        width_m=shape.width_m,
                        sill_m=f.sill_m,
                        height_m=shape.height_m,
                    )
                )
                if 3 * area(op, ref) >= op.width_m * op.height_m + ref.width_m * ref.height_m:
                    edges[key].add(i)
    return len(edges), matching(edges)


def matching(edges):
    owners = {}

    def match(k, seen):
        for i in edges[k] - seen:
            seen.add(i)
            if i not in owners or match(owners[i], seen):
                owners[i] = k
                return True
        return False

    return sum(match(k, set()) for k in edges)


def main():
    real = cases()
    gen = calibrate(x.record(data.Split.TRAIN) for x in real)
    fake = [gen.generate(1000 + i) for i in range(len(real))]
    val = [load(k, s) for k, s in rows() if s == "val"]
    with open("outputs/gf934/coverage.csv", "w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(
            [
                "source",
                "id",
                "walls",
                "levels",
                "perimeter",
                "windows",
                "median_width",
                "slots",
                "ceiling",
                "same_certificate",
                "same_target",
            ]
        )
        for group, items in (("val", val), ("train", real), ("derived", fake)):
            for item in items:
                p = item.plan
                a, b = (compile_plan(p, item.spec, item.site, offset_m=d) for d in (0, 0.002))
                # VAL не используем как учителя даже в диагностике.
                same = (
                    ""
                    if group == "val"
                    else int(project(a, item.windows) == project(b, item.windows))
                )
                perimeter = sum(hypot(w.start.x - w.end.x, w.start.y - w.end.y) for w in p.walls)
                writer.writerow(
                    [
                        group,
                        p.plan_id,
                        len(p.walls),
                        item.spec.full_storeys,
                        perimeter,
                        len(item.windows),
                        median(o.width_m for o in item.windows) if item.windows else "",
                        *ceiling(b, item.windows),
                        int(a.problem.certificates == b.problem.certificates),
                        same,
                    ]
                )
                stream.flush()


if __name__ == "__main__":
    main()
