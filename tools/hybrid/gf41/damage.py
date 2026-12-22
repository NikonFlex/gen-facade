"""Искусственные изменения с известным источником. Чистый SVG и откат — разные цели."""
import json

from genfacade import config
from genfacade.datasets import store
from genfacade.schema import FacadeSheet, Source
from genfacade.validate import errors, validate
from tools import facadebench_defects as defects
from tools.hybrid.gf40 import envelope
from tools.hybrid.gf41 import ledger, repair, repair_report


def evaluate(original, kind, cfg):
    damaged = defects.inject(original.model_dump(mode="json"), kind)
    if not damaged:
        return None
    sheet = FacadeSheet.model_validate(damaged)
    issues = errors(validate(sheet, cfg.checks))
    if not issues:
        return dict(tool=None, valid=True, exact=False, detected=False)
    tool = repair_report.dispatch(sheet, issues, cfg.checks)
    result = repair.patch(sheet, tool, issues, cfg.checks)
    valid = repair.score(sheet, result, issues, cfg)
    geometry = envelope.preserved(original, result)
    finish = all(f.zones == g.zones for f, g in zip(original.facades, result.facades, strict=True))
    return dict(tool=tool, valid=valid["ok"], exact=geometry and finish, geometry=geometry,
                finish=finish, detected=True, shift=valid["distance"], errors=valid["problems"])


def main():
    cfg = config.load()
    rows = []
    for uid in json.loads((ledger.OUT/"manifest.json").read_text())["ids"]:
        target = store.read(ledger.ROOT, Source.SYNTHETIC, uid[3:]).sheet
        clean = repair.score(target, target, [], cfg)
        for kind in (defects.DefectKind.OPENING_OVERLAP, defects.DefectKind.DROP_ALL_ZONES):
            result = evaluate(target, kind, cfg)
            rows.append(dict(uid=uid, kind=kind, revert=clean["ok"], result=result))
    for k in sorted({r["kind"] for r in rows}):
        group = [r for r in rows if r["kind"] == k and r["result"]]
        print(k, len(group), sum(r["revert"] for r in group),
              {s: sum(r["result"][s] for r in group) for s in ("detected", "valid", "exact")})
    (ledger.OUT/"damage.json").write_text(json.dumps(rows, ensure_ascii=False))


if __name__ == "__main__":
    main()
