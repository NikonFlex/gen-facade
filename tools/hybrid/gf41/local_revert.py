"""Вернуть только конфликтующие координаты к снимку перед levels."""
import json
from itertools import combinations

from genfacade import config
from genfacade.follow import follow
from genfacade.schema import OPENINGS
from genfacade.snap import _boxes_overlap
from genfacade.validate import errors, validate
from tools.hybrid.gf41 import ledger, recovery, repair, rescue_check


def restore(base, old, cfg):
    source = repair.positions(old)
    new = base.model_copy(deep=True)
    for face in new.facades:
        items = [w for w in face.elements if w.cls in OPENINGS]
        conflicts = {w.id for a, b in combinations(items, 2)
                     if _boxes_overlap(a, b, cfg.eps_m) for w in (a, b)}
        moved = {}
        for w in items:
            prior = source.get((face.side.index, w.id))
            if w.id not in conflicts or w.fixed or prior is None or prior.cls != w.cls:
                continue
            if (prior.x_m, prior.y_m) != (w.x_m, w.y_m):
                moved[w.id] = w.model_copy(update={"x_m": prior.x_m, "y_m": prior.y_m})
        face.elements = [moved.get(e.id) or follow(e, moved, face.elements) for e in face.elements]
    return new


def main():
    cfg = config.load()
    data = {}
    sheets = list(repair.cases()) + [(key, base) for key, base, old, _ in rescue_check.cases()
                                     if old is None]
    for key, base in sheets:
        issues = errors(validate(base, cfg.checks))
        if not any(v.rule == "overlap" for v in issues):
            continue
        after = restore(base, recovery.previous(key, base, cfg), cfg.checks)
        score = recovery.audit(base, after, cfg, issues)
        data[key] = score
        print(key, score["ok"], score["distance"], score["added"], flush=True)
    (ledger.OUT/"local-revert.json").write_text(json.dumps(data, ensure_ascii=False))


if __name__ == "__main__":
    main()
