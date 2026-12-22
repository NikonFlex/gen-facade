"""Проверка переноса исходных пар после привязки нижнего ряда к плану."""
import json
from pathlib import Path

from genfacade import config
from genfacade.datasets import store
from genfacade.follow import follow
from genfacade.metrics.house_plan import maximum_matching
from genfacade.schema import EPS, ElementClass, FixedField, Mode, Source
from genfacade.snap import _center, _safe_move, _to_plan, snap
from genfacade.train import evaluate, tokens
from genfacade.validate import _run_of
from tools.hybrid.gf40.measure import measure
from tools.hybrid.gf41.ledger import OUT, ROOT


def pairing(low, high, tolerance):
    return maximum_matching([[i for i, x in enumerate(high) if abs(x-y) <= tolerance+EPS]
                             for y in low])


def pairs(face, tol):
    groups = {}
    for w in face.elements:
        if w.cls == ElementClass.WINDOW and w.floor:
            groups.setdefault((_run_of(face, w), w.floor), []).append(w)
    total, ids = 0, []
    for (run, level), low in groups.items():
        high = groups.get((run, level+1), [])
        total += min(len(low), len(high))
        matched = pairing(list(map(_center, low)), list(map(_center, high)), tol)
        ids.extend((low[i].id, high[j].id) for j, i in matched.items())
    return len(ids), total, ids


def follow_axes(original, face, checks):
    by_id = {w.id: w for w in face.elements}
    moved = {}
    for a, b in pairs(original, checks.align_m)[2]:
        if a not in by_id or b not in by_id:
            continue
        low, high = by_id[a], by_id[b]
        if FixedField.X not in low.fixed or high.fixed or high.floor != 2:
            continue
        dx = _center(low)-_center(high)
        if abs(dx) <= checks.align_m:
            continue
        candidate = high.model_copy(update={"x_m": high.x_m+dx})
        if _safe_move(candidate, face, moved, checks.eps_m):
            moved[b] = candidate
    return face.model_copy(update={"elements": [
        moved.get(w.id) or follow(w, moved, face.elements) for w in face.elements]})


def counts(sheet, checks):
    data = [pairs(f, checks.align_m) for f in sheet.facades]
    return [sum(r[i] for r in data) for i in (0, 1)]


def replace(sheet, faces):
    return sheet.model_copy(update={"facades": faces})


def compare(raw, target, cfg):
    checks = cfg.checks
    planned = []
    for f in raw.facades:
        changes = _to_plan(f)
        planned.append(f.model_copy(update={"elements": [
            changes.get(w.id, w) for w in f.elements]}))
    normal = snap(raw, checks)
    joint = replace(normal, [follow_axes(a, b, checks) for a, b in
                             zip(raw.facades, normal.facades, strict=True)])
    old, new = measure(target, normal, cfg), measure(target, joint, cfg)
    reject = new["errors"] != old["errors"] or counts(joint, checks)[0] < counts(normal, checks)[0]
    if reject:
        new, joint = old, normal
    for a, b in zip(normal.facades, joint.facades, strict=True):
        if [w for w in a.elements if w.fixed] != [w for w in b.elements if w.fixed]:
            raise ValueError("изменён план")
    return dict(raw=counts(raw, checks), plan=counts(replace(raw, planned), checks),
                snap=counts(normal, checks), joint=counts(joint, checks), rejected=reject,
                old=old, new=new)


def cases(group, arm, cfg):
    words = tokens.vocabulary(cfg)
    if group == "fresh":
        rows = [r for p in sorted(OUT.glob(f"{arm}-0-*.json")) for r in json.loads(p.read_text())]
    else:
        rows = json.loads(Path(f"outputs/{group}/{arm}.json").read_text())["rows"]
    for row in rows:
        mode = Mode(row["mode"])
        if mode != Mode.WITH_OPENINGS:
            continue
        uid = row["id"]
        if group == "manual":
            target = store.read(Path("../gen-facade/data/samples"), Source.MANUAL, uid).sheet
        else:
            root = ROOT if group == "fresh" else Path("outputs/hold/work")
            target = store.read(root, Source.SYNTHETIC, uid[3:]).sheet
        case = evaluate.Case(uid, mode, [], [], evaluate._as_input(target, mode))
        yield uid, target, evaluate.judge(row["answer"], case, words, cfg).sheet


if __name__ == "__main__":
    cfg = config.load()
    result = []
    for group in ("rotation", "fresh", "manual"):
        for arm in ("adapted", "initial"):
            rows = [dict(id=k, group=group, arm=arm, **compare(r, t, cfg))
                    for k, t, r in cases(group, arm, cfg)]
            result.extend(rows)
            print(group, arm, len(rows), {
                  key: list(map(sum, zip(*(r[key] for r in rows), strict=True)))
                  for key in ("raw", "plan", "snap", "joint")}, flush=True)
            (OUT/"axes.json").write_text(json.dumps(result, ensure_ascii=False))
