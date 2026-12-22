"""Локальные правки по диагностике листа без доступа к эталону."""
import json
import random
from itertools import combinations

from genfacade import accent_repair, config, window_repair
from genfacade.follow import box, follow
from genfacade.render.svg import sheet_svg
from genfacade.schema import OPENINGS, ElementClass, FacadeSheet, MaterialZone, ZoneRole
from genfacade.snap import _boxes_overlap
from genfacade.validate import anchored, errors, validate, validate_svg
from tools.hybrid.gf40 import visual
from tools.hybrid.gf41 import fix_actor, ledger

LABELS = {
    "lower": "Опустить нижнее окно до зазора 5 см между этажами.",
    "lift": "Поднять верхнее окно до зазора 5 см между этажами.",
    "right": "Сдвинуть свободный проём вправо за край соседа при наложении на одном этаже.",
    "center": "Переместить конфликтующее фронтонное окно на середину стены.",
    "clip": "Подрезать выступающий за стену карниз по границам стены.",
    "fill": "Восстановить отсутствующий основной слой отделки от цоколя до карниза.",
    "extend": "Продлить незакреплённую акцентную вставку до цоколя и карниза.",
}


def cases():
    pilot = json.loads((visual.SITE/"layout.json").read_text())
    for r in pilot:
        for arm in ("initial", "adapted"):
            if r[arm]["errors"]:
                key = r[arm]["image"]
                yield key, FacadeSheet.model_validate_json((visual.ART/f"{key}.json").read_text())
    for r in json.loads((ledger.OUT/"rows.json").read_text()):
        for arm in ("initial", "adapted"):
            if r[arm]["errors"]:
                key = f"{r['id']}-{r['mode']}-{arm}-{r['seed']}"
                yield key, FacadeSheet.model_validate_json((ledger.OUT/f"{key}.sheet").read_text())


def moves(face, op, cfg):
    result = {}
    openings = [w for w in face.elements if w.cls in OPENINGS]
    for a, b in combinations(openings, 2):
        if not _boxes_overlap(a, b, cfg.eps_m):
            continue
        low, high = sorted((a, b), key=lambda w: w.y_m)
        if low.floor == high.floor:
            if op == "right" and not high.fixed:
                result[high.id] = high.model_copy(update={"x_m": low.x_m+low.w_m+.05})
        elif op == "lower" and low.cls == ElementClass.WINDOW and not low.fixed:
            result[low.id] = low.model_copy(update={"y_m": high.y_m-low.h_m-.05})
        elif op == "lift" and high.cls == ElementClass.WINDOW and not high.fixed:
            result[high.id] = high.model_copy(update={"y_m": low.y_m+low.h_m+.05})
    return result


def patch(sheet, op, issues, cfg):  # noqa: C901
    edited = sheet.model_copy(deep=True)
    spec = sheet.spec
    for face in edited.facades:
        here = [v for v in issues if v.side == face.side.index]
        if not here:
            continue
        width = face.side.length_m
        moved = moves(face, op, cfg)
        for e in face.elements:
            if op == "center" and not e.fixed and any(
                    v.rule == "slope" and v.element == e.id for v in here):
                moved[e.id] = e.model_copy(update={"x_m": (width-e.w_m)/2})
            if op == "clip" and e.cls == ElementClass.CORNICE:
                right = min(width, e.x_m+e.w_m)
                e.x_m = max(0., e.x_m)
                e.w_m = right-e.x_m
        face.elements = [moved.get(e.id) or follow(e, moved, face.elements) for e in face.elements]
        if op == "fill" and not any(z.role == ZoneRole.MAIN for z in face.zones):
            face.zones.append(MaterialZone.rect(
                ZoneRole.MAIN, "main", (0., spec.plinth_m, width, spec.eaves_m)))
        if op == "extend":
            for i, z in enumerate(face.zones):
                if z.role == ZoneRole.ACCENT:
                    xs, ys = zip(*z.shape, strict=True)
                    if not anchored((min(xs), min(ys), max(xs), max(ys)), face, spec, cfg):
                        face.zones[i] = MaterialZone.rect(
                            z.role, z.material, (min(xs), spec.plinth_m, max(xs), spec.eaves_m))
    return edited


def positions(sheet):
    return {(f.side.index, w.id): w for f in sheet.facades
            for w in f.elements if w.cls in OPENINGS}


def score(before, after, issues, cfg):
    src, dst = positions(before), positions(after)
    allowed = {(v.side, v.element) for v in issues}
    for face in before.facades:
        for a, b in combinations([e for e in face.elements if e.cls in OPENINGS], 2):
            if _boxes_overlap(a, b, cfg.checks.eps_m):
                allowed.update((face.side.index, e.id) for e in (a, b))
    locked = src.keys() == dst.keys()
    distance, collateral = 0., 0
    for k in src.keys() & dst.keys():
        a, b = src[k], dst[k]
        if (a.cls, a.floor, a.w_m, a.h_m) != (b.cls, b.floor, b.w_m, b.h_m):
            locked = False
        if box(a) != box(b):
            if a.fixed:
                locked = False
            distance += abs(a.x_m-b.x_m)+abs(a.y_m-b.y_m)
            collateral += int(k not in allowed)
    problems = [v.message for v in errors(validate_svg(sheet_svg(after, cfg), after, cfg.checks))]
    if not locked or collateral:
        problems.append("изменены защищённые поля")
    return dict(ok=not problems, problems=problems, distance=round(distance, 5),
                locked=locked, collateral=collateral)


def main():
    cfg = config.load()
    layout = cfg.models.layout.model_copy(update={"window_repair": True, "accent_repair": True})
    models = cfg.models.model_copy(update={"layout": layout})
    cfg = cfg.model_copy(update={"models": models})
    rng = random.Random(860)  # noqa: S311
    prompts, results = [], []
    for key, base in cases():
        issues = errors(validate(base, cfg.checks))
        prompt = " ".join(f"Стена {v.side}. {v.message}." for v in issues)
        options = list(LABELS)
        rng.shuffle(options)
        scores, feedback = {}, []
        old = score(base, base, issues, cfg)
        for op in options:
            trial = patch(base, op, issues, cfg.checks)
            stats = old if trial == base else score(base, trial, issues, cfg)
            scores[op] = stats
            feedback.append("Проверка пройдена" if stats["ok"] else " ".join(stats["problems"]))
        stock, _ = window_repair.repair(base, cfg)
        stock, _ = accent_repair.repair(stock, cfg)
        control = score(base, stock, issues, cfg)
        good = [k for k in options if scores[k]["ok"]]
        print(key, len(issues), good, control["ok"], flush=True)
        prompts.append(dict(prompt=prompt, options=[LABELS[k] for k in options], feedback=feedback))
        results.append(dict(key=key, options=options, stock=control, scores=scores))
    fix_actor.SOURCE.write_text(json.dumps(prompts, ensure_ascii=False, indent=2))
    (ledger.OUT/"repairs.json").write_text(json.dumps(results, ensure_ascii=False))


if __name__ == "__main__":
    main()
