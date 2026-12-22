"""Проверка решений и сохранности разрешённого изменения."""
import json
import random

from genfacade import config
from genfacade.datasets import store
from genfacade.schema import ElementClass, FacadeSheet, Source, WindowGrid
from genfacade.validate import errors, validate
from tools import facadebench_defects as defects
from tools.hybrid.gf41 import confirm, ledger, repair, rescue


def grid(sheet, value):
    out = sheet.model_copy(deep=True)
    out.spec.window_grid = value
    for face in out.facades:
        for w in face.elements:
            if w.cls == ElementClass.WINDOW:
                w.variant.muntin = value
    return out


def cases():
    for row in json.loads((confirm.OUT/"rows.json").read_text()):
        for arm in ledger.ARMS:
            if row[arm]["errors"]:
                uid = f"{row['id']}-{row['mode']}-{arm}-{row['seed']}"
                sheet = FacadeSheet.model_validate_json((confirm.OUT/f"{uid}.sheet").read_text())
                yield uid, sheet, None, None
    for uid in json.loads((ledger.OUT/"manifest.json").read_text())["ids"]:
        old = store.read(ledger.ROOT, Source.SYNTHETIC, uid[3:]).sheet
        value = (WindowGrid.NONE if old.spec.window_grid == WindowGrid.COLONIAL
                 else WindowGrid.COLONIAL)
        target = grid(old, value)
        for kind in (defects.DefectKind.OPENING_OVERLAP, defects.DefectKind.DROP_ALL_ZONES):
            raw = defects.inject(target.model_dump(mode="json"), kind)
            yield f"{uid}-{kind}", FacadeSheet.model_validate(raw), old, target


def prepare(base, cfg, rng):
    issues = errors(validate(base, cfg.checks))
    parts = [f"{v.rule}, стена {v.side}: {v.message}" for v in issues]
    for (side, key), w in repair.positions(base).items():
        if side in {v.side for v in issues if v.rule == "overlap"}:
            parts.append(f"{key} {w.cls} этаж {w.floor} x={w.x_m} y={w.y_m} "
                         f"ширина {w.w_m} высота {w.h_m} закреплён={bool(w.fixed)}")
    keys = list(repair.LABELS)
    rng.shuffle(keys)
    feedback = {}
    for key in keys:
        result = repair.patch(base, key, issues, cfg.checks)
        score = repair.score(base, result, issues, cfg)
        feedback[key] = "OK" if score["ok"] else " ".join(score["problems"])
    return dict(prompt="\n".join(parts), options={k: repair.LABELS[k] for k in keys},
                feedback=feedback)


def freeze():
    cfg = config.load()
    rng = random.Random(421860)  # noqa: S311
    data = [prepare(base, cfg, rng) for _, base, _, _ in cases()]
    print(len(data), [k for d in data for k, v in d["feedback"].items() if v == "OK"])
    raw = json.dumps(data, ensure_ascii=False, indent=2)
    if len(data) != 34 or (rescue.SOURCE.exists() and rescue.SOURCE.read_text() != raw):
        raise ValueError("изменились входы")
    rescue.SOURCE.write_text(raw)
