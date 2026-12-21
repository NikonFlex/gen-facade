"""gf#854 · Independent checks on the two paths into the step 4 representation."""

import math
from operator import attrgetter

from genfacade import pipeline, roof, snap
from genfacade.metrics import prompt
from genfacade.plan.preprocess import preprocess
from genfacade.schema import EPS, OPENINGS, Mode, Opening, OpeningKind, OpeningVariant, ZoneRole
from genfacade.train import tokens
from tools.hybrid.fresh import bridge32, bridge32_probe


def outline_error(reference, other):
    def relative(plan):
        x0, y0 = plan.outline[0]
        return [(x - x0, y - y0) for x, y in plan.outline]

    return max(math.dist(a, b) for a, b in zip(relative(reference), relative(other), strict=True))


def _side_error(expected, actual):
    if (expected.index, expected.has_entrance, expected.forbidden) != (
        actual.index,
        actual.has_entrance,
        actual.forbidden,
    ):
        return True
    if math.dist(expected.orientation, actual.orientation) > EPS:
        return True
    if abs(expected.length_m - actual.length_m) > EPS:
        return True
    if len(expected.openings) != len(actual.openings):
        return True
    by_x = attrgetter("x_m")
    for a, b in zip(
        sorted(expected.openings, key=by_x), sorted(actual.openings, key=by_x), strict=True
    ):
        if (a.kind, a.external) != (b.kind, b.external):
            return True
        if abs(a.x_m - b.x_m) > EPS or abs(a.width_m - b.width_m) > EPS:
            return True
    return False


def condition_error(full, actual, mode):
    if len(full) != len(actual):
        return True
    for side, other in zip(full, actual, strict=True):
        visible = [o for o in side.openings if tokens.given(o.kind, mode)]
        if _side_error(side.model_copy(update={"openings": visible}), other):
            return True
    return False


def _count(sides):
    return sum(len(s.openings) for s in sides)


def extra_door(sides, thickness):
    altered = [s.model_copy(deep=True) for s in sides]
    wall = altered[2]
    door = Opening(kind=OpeningKind.DOOR, x_m=(wall.length_m - 1) / 2, width_m=1)
    wall.openings.insert(1, door)
    draft = bridge32.draft(altered, thickness)
    blind = bridge32.metric_plan(draft, altered, Mode.BLIND)
    given = sum(tokens.given(o.kind, Mode.BLIND) for s in altered for o in s.openings)
    return {
        "given": given,
        "visible": _count(blind.sides),
        "mismatch": condition_error(altered, blind.sides, Mode.BLIND),
    }


def _plan_errors(ref, other):
    bridge32.verify_gaps(other)
    outline = outline_error(ref, other)
    rows = zip(ref.sides, other.sides, strict=True)
    bad = [s.index for s, t in rows if _side_error(s, t)]
    return {
        "width": other.sides[0].length_m,
        "outline_m": outline,
        "bad_sides": bad,
        "visible": _count(other.sides),
        "passed": not bad and outline <= EPS,
    }


def paths(sides, thickness, svg, cfg):
    draft = bridge32.draft(sides, thickness)
    metrics, parsed, summary = {}, {}, {}
    for mode in Mode:
        ref = metrics[mode] = bridge32.metric_plan(draft, sides, mode)
        p = parsed[mode] = preprocess(svg, mode, cfg.plan)
        summary[mode] = _plan_errors(ref, p)
        summary[mode]["condition_error"] = condition_error(sides, ref.sides, mode)
    return metrics, parsed, summary


def _zones(wall):
    return sorted((z.role, z.material, sorted(z.shape)) for z in wall.zones)


def _windows(wall):
    return [
        (e.cls, e.floor, e.variant)
        for e in sorted(wall.elements, key=lambda e: e.x_m)
        if e.cls in OPENINGS
    ]


def compare_labels(source, result):
    if source.spec != result.spec:
        raise ValueError("Подмена параметров или палитры")
    for a, b in zip(source.facades, result.facades, strict=True):
        if a.side.index != b.side.index or _windows(a) != _windows(b):
            raise ValueError("Изменены этаж, тип или переплёт проёма")
        for (r, m, p), (s, n, q) in zip(_zones(a), _zones(b), strict=True):
            if (r, m) != (s, n) or any(math.dist(x, y) > EPS for x, y in zip(p, q, strict=True)):
                raise ValueError("Изменена зона отделки")
    return bridge32_probe._deviation(source, result)


def claims(text, sheet, cfg):
    check = prompt.evaluate(text, sheet, cfg)
    return [dict(kind=r.claim.kind, passed=r.passed) for r in check.results]


def mode_check(sample, plan, row, cfg):
    words, at, mode = row
    if words != tokens.encode(sample.sheet, mode, cfg):
        raise ValueError("Подмена последовательности")
    expected = pipeline.walls(sample.sheet.spec, plan)
    actual = tokens.given_sides(tokens.bare(sample.sheet), mode)
    prefix = words[:at] == tokens.condition(expected, mode, cfg)
    given = [wall.side for wall in actual.facades]
    mismatch = condition_error(given, plan.sides, Mode.WITH_OPENINGS)
    decoded = tokens.decode(words[at:], actual, cfg)
    snapped = snap.snap(decoded, cfg.checks)
    before = compare_labels(sample.sheet, decoded)
    after = compare_labels(sample.sheet, snapped)
    violations = bridge32_probe.issues(snapped, cfg)
    matches = max(*before.values(), *after.values()) <= EPS
    return {
        "tokens": len(words),
        "prefix": prefix,
        "condition_mismatch": mismatch,
        "given": _count(given),
        "visible": _count(plan.sides),
        "derived": [e.cls for w in snapped.facades for e in w.elements if e.cls not in OPENINGS],
        "before": before,
        "after": after,
        "validation": violations,
        "passed": prefix and not mismatch and matches and not violations,
    }


def frame(cells):
    xs = {c["x"] for c in cells}
    ys = {c["y"] for c in cells}
    pairs = {(c["x"], c["y"]) for c in cells}
    if not pairs or len(pairs) != len(xs) * len(ys) or len(pairs) != len(cells):
        raise ValueError("Неполный переплёт")
    return OpeningVariant(cols=len(xs), rows=len(ys))


def modes_pass(rows):
    return set(rows) == set(Mode) and all(row["passed"] for row in rows.values())


def top_error(line, index, vertices, base):
    # Studio exterior x starts at the end of the clockwise plan segment.
    end = line.corners[index]
    start = line.corners[(index + 1) % len(line.corners)]
    length = math.dist(start, end)
    if abs(vertices[0][0]) > EPS or abs(vertices[-1][0] - length) > EPS:
        raise ValueError("Граница крыши не покрывает стену")
    dx, dy = ((a - b) / length for a, b in zip(end, start, strict=True))
    return max(
        abs(line.height((start[0] + x * dx, start[1] + x * dy)) - y - base) for x, y in vertices
    )


def source_labels(sheet, house, level):
    line = roof.roofline(sheet)
    if line is None:
        raise ValueError("Нет плоскости крыши")
    heights = []
    zones = 0
    base = house["c"]["base"]
    for i, index in enumerate(level["walls"]):
        wall = house["walls"][index]
        facade = sheet.facades[i]
        heights.append(top_error(line, i, wall["top"], base))
        if {z.role for z in facade.zones} != {ZoneRole.PLINTH, ZoneRole.MAIN}:
            raise ValueError("Не хватает роли отделки")
        for zone in facade.zones:
            bottom, top = (
                (0, base) if zone.role is ZoneRole.PLINTH else (base, base + house["eaves"])
            )
            if zone.material != zone.role.value or sorted(zone.shape) != sorted(
                (x, y) for x in (0, wall["length"]) for y in (bottom, top)
            ):
                raise ValueError("Несовпадение отделки с заданием")
            zones += 1
    return {"roof_error_m": max(heights), "zones": zones}


def opening_error(sheet, house, level):
    cuts = {
        (p["wall"], p["opening"]): p["cut"]
        for p in house.get("decor", {}).get("parts", [])
        if "cut" in p
    }
    errors = []
    for facade, index in zip(sheet.facades, level["walls"], strict=True):
        openings = house["walls"][index]["openings"]
        for i, (obj, element) in enumerate(zip(openings, facade.elements, strict=True)):
            x = obj["u"] - obj["width"] / 2
            y0, y1 = obj["b"], obj["t"]
            if (index, i) in cuts:
                ys = [y for _, y in cuts[index, i]]
                y0, y1 = min(ys), max(ys)
            errors.extend(
                (
                    abs(element.x_m - x),
                    abs(element.w_m - obj["width"]),
                    abs(element.y_m - (house["c"]["base"] + y0)),
                    abs(element.h_m - (y1 - y0)),
                )
            )
    return max(errors)
