"""Диагностика представимости на VAL. Эталоны доступны лишь оракулу."""

from itertools import product
from math import hypot

from archive import write_csv
from capacity import matching
from compare import area
from dev import load, rows

from lume.pipeline.study import compile_plan


def variants(slot, ref, span, pitch):
    f = slot.frame
    if f.wall_id != ref.wall_id or abs(f.sill_m - ref.sill_m) > pitch / 2:
        return
    sizes = {(s.width_m, s.height_m) for s in slot.pool}
    for x, z, d in product([0, 1], repeat=3):
        for w, h in sizes | {(ref.width_m, ref.height_m)} if d else sizes:
            left = ref.offset_m + (ref.width_m - w) / 2 if x else f.center_m - w / 2
            bottom = ref.sill_m if z else f.sill_m
            left = max(0, min(span - w, left)) if x else left
            if left < -1e-8 or left + w > span + 1e-8 or bottom + h > pitch * f.storey + 1e-8:
                continue
            op = ref.model_copy(update=dict(offset_m=left, sill_m=bottom, width_m=w, height_m=h))
            if 3 * area(op, ref) >= w * h + ref.width_m * ref.height_m:
                yield f"x{x}z{z}d{d}"
                break


def main():
    report = []
    for k, s in rows():
        if s != "val":
            continue
        item = load(k, s)
        c = compile_plan(item.plan, item.spec, item.site)
        spans = {
            w.wall_id: hypot(w.start.x - w.end.x, w.start.y - w.end.y) for w in item.plan.walls
        }
        pitch = item.plan.wings[0].eave_height_m / item.spec.full_storeys
        edges = {f"x{x}z{z}d{d}": {} for x, z, d in product([0, 1], repeat=3)}
        for key, slot in c.slots.items():
            if slot.fixed:
                continue
            for i, ref in enumerate(item.windows):
                for code in variants(slot, ref, spans[slot.frame.wall_id], pitch):
                    edges[code].setdefault(key, set()).add(i)
        report.append(
            dict(
                id=k, windows=len(item.windows), **{code: matching(e) for code, e in edges.items()}
            )
        )
    write_csv("oracle.csv", report)


if __name__ == "__main__":
    main()
