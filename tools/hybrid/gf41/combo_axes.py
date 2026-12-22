"""Пары по реальным отметкам этажей и контроль сдвига закреплённых проёмов."""
import json

from genfacade import config
from genfacade.metrics.measures import floor_of, storeys
from genfacade.schema import ElementClass, Mode
from genfacade.snap import snap
from genfacade.train import evaluate, tokens
from tools.hybrid.gf41 import axes, combo


def physical(sheet, checks):
    solid = storeys(sheet).model_copy(deep=True)
    for face in solid.facades:
        for w in face.elements:
            if w.cls == ElementClass.WINDOW:
                level = floor_of(w, sheet.spec)
                w.floor = level if level <= sheet.spec.floors else None
    return axes.counts(solid, checks)


def shifted(sheet):
    trial = sheet.model_copy(deep=True)
    w = next((e for f in trial.facades for e in f.elements if e.fixed), None)
    if w is None:
        return None
    w.x_m += .01
    return combo.locks(sheet) != combo.locks(trial)


def inspect(raw, record, seed, checks):
    base = snap(raw, checks)
    joint = axes.replace(base, [axes.follow_axes(a, b, checks)
                                for a, b in zip(raw.facades, base.facades, strict=True)])
    old, new = (record["arms"][k]["stats"][seed] for k in ("base", "axes"))
    if new["axes"] != axes.counts(joint, checks):
        raise ValueError("расхождение с принятым листом")
    return dict(uid=record["uid"], group=record["group"], mode=record["mode"], seed=seed,
                before=physical(base, checks), after=physical(joint, checks),
                unchanged=base == joint, equal=combo.locks(base) == combo.locks(joint),
                mutation=shifted(joint), tags=old["axes"])


def main():
    cfg = config.load()
    words = tokens.vocabulary(cfg)
    records = json.loads(combo.OUT.read_text())
    records.extend(json.loads(combo.OUT.with_name("combo411.json").read_text()))
    index = {(r["group"], r["uid"], r["mode"]): r for r in records}
    results = []
    for group in ("411000", "421000", "val"):
        for uid, mode, target, answers in combo.inputs(group):
            case = evaluate.Case(uid, mode, [], [], evaluate._as_input(target, mode))
            for seed, answer in enumerate(answers):
                raw = evaluate.judge(answer, case, words, cfg).sheet
                results.append(inspect(raw, index[group, uid, mode], seed, cfg.checks))
        rows = [r for r in results if r["group"] == group and r["mode"] == Mode.WITH_OPENINGS]
        print(group, [list(map(sum, zip(*(r[k] for r in rows), strict=True)))
                      for k in ("before", "after")], sum(r["mutation"] is True for r in rows))
    print("locks", sum(r["equal"] for r in results), "blind differences",
          sum(not r["unchanged"] for r in results if r["mode"] == Mode.BLIND))
    combo.OUT.with_name("combo-axes.json").write_text(json.dumps(results))


if __name__ == "__main__":
    main()
