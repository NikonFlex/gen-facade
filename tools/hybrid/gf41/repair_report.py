"""Сверка слепого выбора действий с локальным исполнителем."""
import json
from itertools import combinations

from genfacade import config
from genfacade.follow import follow
from genfacade.render.svg import sheet_svg
from genfacade.schema import OPENINGS
from genfacade.snap import _boxes_overlap
from genfacade.validate import errors, validate
from tools.hybrid.gf40 import visual
from tools.hybrid.gf41 import fix_actor, ledger, repair


def dispatch(sheet, issues, checks):
    issue = issues[0]
    if issue.rule == "finish":
        return "fill" if "без отделки" in issue.message else "extend"
    if issue.rule == "slope":
        return "center"
    if issue.rule == "outside":
        return "clip"
    for f in sheet.facades:
        openings = [w for w in f.elements if w.cls in OPENINGS]
        for a, b in combinations(openings, 2):
            if _boxes_overlap(a, b, checks.eps_m):
                return "right" if a.floor == b.floor else "lower"
    return None


def closer(sheet, issues, cfg):
    v = next(v for v in issues if v.rule == "slope")
    best = repair.patch(sheet, "center", issues, cfg.checks)
    f = next(f for f in sheet.facades if f.side.index == v.side)
    w = next(w for w in f.elements if w.id == v.element)
    dx = (f.side.length_m-w.w_m)/2-w.x_m
    left, right = 0., 1.
    for _ in range(12):
        mid = (left+right)/2
        trial = sheet.model_copy(deep=True)
        face = next(face for face in trial.facades if face.side.index == v.side)
        moved = {w.id: w.model_copy(update={"x_m": w.x_m+mid*dx})}
        face.elements = [moved.get(e.id) or follow(e, moved, f.elements) for e in f.elements]
        if errors(validate(trial, cfg.checks)):
            left = mid
        else:
            best, right = trial, mid
    return best


def score_choices(row, history):
    options = row["options"]
    proposed = [options[h["id"]-1] if h["id"] else None for h in history]
    passed = [op for op in proposed if op and row["scores"][op]["ok"]]
    return dict(first=proposed[0] in passed, last=proposed[-1] in passed,
                accepted=passed[0] if passed else None, any=bool(passed),
                repeated_failure=sum(op in proposed[:j] and op not in passed
                                     for j, op in enumerate(proposed)),
                proposals=proposed)


def main():
    cfg = config.load()
    rows = json.loads((ledger.OUT/"repairs.json").read_text())
    prompts = json.loads(fix_actor.SOURCE.read_text())
    choices = visual.SITE.parent/"repair/series/choices.json"
    runs = json.loads(choices.read_text()) if choices.exists() else {}
    output = []
    for i, (row, q, case) in enumerate(zip(rows, prompts, repair.cases(), strict=True)):
        key, sheet = case
        if key != row["key"] or q["options"] != [repair.LABELS[k] for k in row["options"]]:
            raise ValueError(key)
        issues = errors(validate(sheet, cfg.checks))
        op = dispatch(sheet, issues, cfg.checks)
        new = repair.patch(sheet, op, issues, cfg.checks)
        score = repair.score(sheet, new, issues, cfg)
        if score != row["scores"][op]:
            raise ValueError(key)
        detail = {k: score_choices(row, histories[i]) for k, histories in runs.items()}
        if op == "center":
            alt = closer(sheet, issues, cfg)
            print("slope", repair.score(sheet, alt, issues, cfg), flush=True)
        for tag, data in [("before", sheet), ("after", new)]:
            (visual.ART/f"repair-{i}-{tag}.svg").write_text(sheet_svg(data, cfg))
        output.append(dict(key=key, prompt=q["prompt"], tool=repair.LABELS[op], score=score,
                           stock=row["stock"], arms=detail))
    for arm in runs:
        print(arm, {k: sum(r["arms"][arm][k] for r in output)
                    for k in ("first", "last", "any", "repeated_failure")})
    print("stock", sum(r["stock"]["ok"] for r in output),
          "rule", sum(r["score"]["ok"] for r in output))
    (visual.SITE/"repair.json").write_text(json.dumps(output, ensure_ascii=False))


if __name__ == "__main__":
    main()
