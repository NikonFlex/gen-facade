"""Два независимых чтения плана и восстановление эталона шага 4 (gf#855)."""

import hashlib

from genfacade import parts, roof, snap, validate
from genfacade.datasets import genplan_writer as writer
from genfacade.plan.preprocess import ENTRANCE_WIDTH_M, preprocess
from genfacade.schema import EPS, OPENINGS, Mode, Source
from genfacade.train import constraints, tokens


class Reject(ValueError):
    """Известная причина исключения всего дома."""


def require(ok, reason):
    if not ok:
        raise Reject(reason)


def metric(draft, plan, pad):
    """Прямоугольники в метрах от начала черновика, до и после записи SVG."""
    expected = []
    for r in draft.runs:
        edge = r.start_m
        for o in sorted(r.openings, key=lambda x: x.at_m):
            if o.hole is writer.Hole.ENTRANCE:
                require(abs(o.width_m - ENTRANCE_WIDTH_M) < EPS, "entrance")
            if edge < o.at_m - EPS:
                expected.append(("wall", writer._band(draft, r, edge, o.at_m)))
            edge = o.at_m + o.width_m
            if o.hole is writer.Hole.PASSAGE:
                continue
            kind = o.hole.value
            expected.append((kind, writer._band(draft, r, o.at_m, edge)))
        if edge < r.end_m - EPS:
            expected.append(("wall", writer._band(draft, r, edge, r.end_m)))
    parsed = [("wall", w) for w in plan.walls] + [(o.kind, o.rect) for o in plan.openings]
    require(len(parsed) == len(expected), "plan_count")
    dx, dy = zip(*plan.outline, strict=True)
    delta = max(abs(max(dx) - min(dx) - draft.width_m), abs(max(dy) - min(dy) - draft.depth_m))
    for kind, rect in parsed:
        actual = [v - pad for v in (rect.x0_m, rect.y0_m, rect.x1_m, rect.y1_m)]
        dist, i = min(
            (
                (max(abs(a - b) for a, b in zip(actual, box, strict=True)), i)
                for i, (name, box) in enumerate(expected)
                if name == kind
            ),
            default=(1, -1),
        )
        require(i >= 0, "plan_kind")
        delta = max(delta, dist)
        expected.pop(i)
    require(delta <= 0.01 + EPS, "scale")
    return delta


def boxes(f):
    return sorted(
        (e for e in f.elements if e.cls in OPENINGS), key=lambda e: (e.cls, e.floor or 0, e.x_m)
    )


def measure(sheet, other, cfg):
    delta = zone = 0.0
    require(len(sheet.facades) == len(other.facades), "wall_count")
    for wall, result in zip(sheet.facades, other.facades, strict=True):
        before, after = boxes(wall), boxes(result)
        require(len(before) == len(after), "opening_count")
        for a, b in zip(before, after, strict=True):
            require((a.cls, a.floor) == (b.cls, b.floor), "opening_class")
            require(a.variant == b.variant and a.material == b.material, "variant")
            delta = max(
                delta,
                abs(a.x_m - b.x_m),
                abs(a.y_m - b.y_m),
                abs(a.w_m - b.w_m),
                abs(a.h_m - b.h_m),
            )
        require(len(wall.zones) == len(result.zones), "zone_count")
        for u, v in zip(wall.zones, result.zones, strict=True):
            require(
                (u.role, u.material, len(u.shape)) == (v.role, v.material, len(v.shape)), "zone"
            )
            for (x, y), (xx, yy) in zip(u.shape, v.shape, strict=True):
                zone = max(zone, abs(x - xx), abs(y - yy))
    require(delta <= cfg.tokens.grid_m + EPS, "opening_delta")
    require(zone <= cfg.tokens.grid_m + EPS, "zone_delta")
    return delta, zone


def fixed(sheet):
    for f in sheet.facades:
        expected = sorted(f.side.openings, key=lambda o: o.x_m)
        actual = sorted((e for e in boxes(f) if e.fixed), key=lambda e: e.x_m)
        require(len(expected) == len(actual), "fixed_count")
        for o, e in zip(expected, actual, strict=True):
            require(
                e.cls == snap.PLAN_CLASS[o.kind]
                and e.floor == 1
                and max(abs(o.x_m - e.x_m), abs(o.width_m - e.w_m)) <= EPS,
                "fixed",
            )


def valid(sheet, stage, cfg):
    errors = validate.errors(validate.validate(sheet, cfg.checks))
    if errors:
        raise Reject(f"{stage}:{errors[0].rule}")


def digest(words):
    return hashlib.sha256("\n".join(words).encode()).hexdigest()


def readback(sample, plan, mode, cfg):
    bare = tokens.bare(sample.sheet)
    for f, side in zip(bare.facades, plan.sides, strict=True):
        f.side = side
    bare = roof.with_covered(bare)
    actual = dict(parts.records(sample.id, bare))
    words = tokens.vocabulary(cfg)
    number = {word: i for i, word in enumerate(words)}
    vocab = constraints.Vocab(words)
    hashes = {}
    delta = zone = 0.0
    restored = {}
    for name, unit in parts.records(sample.id, sample.sheet):
        inp = actual[name]
        require(tokens.condition(unit, mode, cfg) == tokens.condition(inp, mode, cfg), "condition")
        require(tokens.given_sides(tokens.bare(unit), mode) == inp, "sides")
        seq = tokens.encode(unit, mode, cfg)
        hashes[name] = digest(seq)
        answer = seq[seq.index(tokens.Mark.ANSWER) :]
        guard = constraints.guard(inp, mode, vocab, cfg)
        if guard is None:
            raise Reject("no_guard")
        for word in answer[1:]:
            t = number[word]
            require(t not in guard.banned(), f"guard:{word}")
            guard.step(t)
        decoded = tokens.decode(answer, inp, cfg)
        snapped = snap.snap(decoded, cfg.checks)
        fixed(snapped)
        for out in (decoded, snapped):
            d, z = measure(unit, out, cfg)
            delta = max(delta, d)
            zone = max(zone, z)
        restored[unit.spec.floors] = snapped
    if parts.stepped(bare):
        pcs = {n: p for n, (_, p) in parts.sub_sheets(bare).items()}
        whole = parts.merge(bare, restored, pcs)
    else:
        whole = restored[bare.spec.floors]
    fixed(whole)
    valid(whole, "snap", cfg)
    return {"opening_m": delta, "zone_m": zone, "hashes": hashes}


def check(sample, draft, svg, cfg):
    require(sample.sheet == roof.with_covered(sample.sheet), "coverage")
    valid(sample.sheet, "source", cfg)
    delta = metric(draft, sample.plan, cfg.synthetic.canvas.margin_m)
    records = {}
    for mode in Mode:
        plan = preprocess(svg, mode, cfg.plan)
        if mode is Mode.WITH_OPENINGS:
            require(plan.model_copy(update={"source": Source.SYNTHETIC}) == sample.plan, "plan")
        records[mode] = readback(sample, plan, mode, cfg)
    return {"plan_m": delta, "modes": records}
