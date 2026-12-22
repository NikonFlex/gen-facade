"""Разбор сбоев уровня дверей и отдельная проверка блокировки по полям."""
import json
from pathlib import Path
from statistics import median

from genfacade import config
from genfacade.follow import follow
from genfacade.schema import ElementClass
from genfacade.validate import errors, validate
from tools.hybrid.gf41 import ledger, recovery, repair, rescue_check


def align_window(base, cfg):
    trial = base.model_copy(deep=True)
    wall = trial.facades[0]
    low = next(e for e in wall.elements if e.id == "e3")
    siblings = [e.y_m for e in wall.elements if e.cls == low.cls and e.floor == low.floor
                and e.id != low.id]
    moved = {low.id: low.model_copy(update={"y_m": median(siblings)})}
    wall.elements = [moved.get(e.id) or follow(e, moved, wall.elements) for e in wall.elements]
    stats = recovery.audit(base, trial, cfg, errors(validate(base, cfg.checks)))
    a, b = repair.positions(base), repair.positions(trial)
    stats["fixed_fields"] = a.keys() == b.keys() and all(
        getattr(w, field.value) == getattr(b[k], field.value)
        for k, w in a.items() for field in w.fixed)
    stats["y"] = [low.y_m, moved[low.id].y_m]
    return stats


def replay():
    rows = json.loads((ledger.OUT/"repairs.json").read_text())
    records = json.loads(Path("outputs/repair/series/choices.json").read_text())
    result = {}
    for arm, histories in records.items():
        outcomes = []
        for r, history in zip(rows, histories, strict=True):
            keys = [r["options"][json.loads(h["raw"])["id"]-1] for h in history]
            outcomes.append([r["scores"][key]["ok"] for key in keys])
        result[arm] = [sum(x[0] for x in outcomes), sum(x[-1] for x in outcomes),
                       sum(map(any, outcomes))]
    return result


def doors(sheet):
    return [(e.id, e.floor, e.y_m, e.h_m) for e in sheet.facades[0].elements
            if e.cls == ElementClass.DOOR]


def main():
    cfg = config.load()
    result = dict(replay=replay())
    for key, base, old, _ in rescue_check.cases():
        if old is not None:
            break
        if key == "r3-h04-with_openings-initial-1":
            result["align"] = align_window(base, cfg)
            restored = recovery.stock(base, cfg)
            result["fallback"] = recovery.audit(
                base, restored, cfg, errors(validate(base, cfg.checks)))
            result["moved"] = [(side, uid, w.x_m, new.x_m)
                               for (side, uid), w in repair.positions(base).items()
                               if (new := repair.positions(restored)[side, uid]).x_m != w.x_m]
        if any(v.rule == "door_low" for v in errors(validate(base, cfg.checks))):
            result[key] = [doors(recovery.previous(key, base, cfg)), doors(base)]
    rows = json.loads((ledger.OUT/"recovery.json").read_text())
    result["cascade"] = [r["key"] for r in rows if r["key"].startswith("r3-")
                         and (r["program"]["ok"] or r["stock"]["ok"])]
    print(result)
    (ledger.OUT/"recovery-probe.json").write_text(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
