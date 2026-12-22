"""Аудит ранее сгенерированных листов с восстановлением версии до levels."""
import json
from collections import Counter
from pathlib import Path

from genfacade import accent_repair, config, window_repair
from genfacade.datasets import store
from genfacade.render.svg import sheet_svg
from genfacade.schema import Mode, Severity, Source
from genfacade.snap import snap, snap_side
from genfacade.train import evaluate, tokens
from genfacade.validate import errors, svg_sheet, validate, validate_svg
from tools.hybrid.gf41 import confirm, ledger, repair, repair_report, rescue, rescue_check

CHOICES = Path("outputs/rescue/series/rescue.json")


def previous(key, base, cfg):
    if key.startswith("r"):
        prefix, name, mode, arm, seed = key.split("-")
        root, out = (confirm.ROOT, confirm.OUT) if prefix == "r3" else (ledger.ROOT, ledger.OUT)
        rows = [r for p in out.glob(f"{arm}-{seed}-*.json") for r in json.loads(p.read_text())
                if (r["id"], r["mode"]) == (f"{prefix}-{name}", mode)]
        row, = rows
    else:
        name, mode, seed, arm = key.split("-")
        root = Path("tmp/measure")
        row = json.loads(Path(f"outputs/gpt/series/{arm}/{seed}/{name}-{mode}.json").read_text())
    target = store.read(root, Source.SYNTHETIC, name).sheet
    case = evaluate.Case(name, Mode(mode), [], [], evaluate._as_input(target, Mode(mode)))
    raw = evaluate.judge(row["answer"], case, tokens.vocabulary(cfg), cfg).sheet
    if snap(raw, cfg.checks).model_dump(mode="json") != base.model_dump(mode="json"):
        raise ValueError(f"{key}: восстановленный лист отличается")
    return raw.model_copy(update={"facades": [
        snap_side(f, cfg.checks, raw.spec.floors) for f in raw.facades]})


def openings(sheet):
    return Counter((side, w.cls, w.floor, *(round(x, 5) for x in (w.x_m, w.y_m, w.w_m, w.h_m)))
                   for (side, _), w in repair.positions(sheet).items())


def warnings(sheet, cfg):
    return Counter((v.rule, v.side, v.element)
                   for v in validate_svg(sheet_svg(sheet, cfg), sheet, cfg.checks)
                   if v.severity == Severity.WARNING)


def protected(src, dst, issues):
    a, b = repair.positions(src), repair.positions(dst)
    attrs = ("variant", "fixed", "material", "parent")
    if src.spec != dst.spec or a.keys() != b.keys():
        return False
    if any(getattr(a[k], f) != getattr(b[k], f) for k in a for f in attrs):
        return False
    sides = {v.side for v in issues}
    return all(x.side == y.side and (x.side.index in sides or x == y)
               for x, y in zip(src.facades, dst.facades, strict=True))


def audit(base, result, cfg, issues):
    score = repair.score(base, result, issues, cfg)
    svg = sheet_svg(result, cfg)
    score.update(svg=not errors(validate_svg(svg, result, cfg.checks)),
                 same=openings(result) == openings(svg_sheet(svg, result)),
                 protected=protected(base, result, issues),
                 added=sum((warnings(result, cfg)-warnings(base, cfg)).values()))
    return score


def stock(base, cfg):
    layout = cfg.models.layout.model_copy(update={"window_repair": True, "accent_repair": True})
    enabled = cfg.model_copy(update={"models": cfg.models.model_copy(update={"layout": layout})})
    sheet, _ = window_repair.repair(base, enabled)
    return accent_repair.repair(sheet, enabled)[0]


def check(key, base, cfg, old):
    issues = errors(validate(base, cfg.checks))
    op = repair_report.dispatch(base, issues, cfg.checks)
    result = repair.patch(base, op, issues, cfg.checks)
    row = dict(key=key, op=op, program=audit(base, result, cfg, issues),
               stock=repair.score(base, stock(base, cfg), issues, cfg))
    if old is None:
        before = previous(key, base, cfg)
        row["rollback"] = audit(base, before, cfg, issues)
        row["before"] = [v.message for v in errors(validate(before, cfg.checks))]
    else:
        row["rollback"] = repair.score(old, old, [], cfg)
    return row


def verify_action(row, history, case):
    for reply in history:
        if reply["ok"] != (case["feedback"].get(reply["op"]) == "OK"):
            raise ValueError(row["key"])
    row.update(first=history[0]["ok"], accepted=history[-1]["ok"],
               actions=[r["op"] for r in history],
               possible=[k for k, v in case["feedback"].items() if v == "OK"])


def main(saved=()):
    cfg = config.load()
    rows = []
    checkpoint = Path("tmp/rescue-progress.jsonl")
    cache = {r["key"]: r for r in saved}
    checkpoint.write_text("")
    for key, base in repair.cases():
        rows.append(cache.get(key) or check(key, base, cfg, None))
        with checkpoint.open("a") as f:
            print(json.dumps(rows[-1]), file=f)
        print(key, rows[-1]["rollback"]["svg"], flush=True)
    records = json.loads(CHOICES.read_text())
    inputs = json.loads(rescue.SOURCE.read_text())
    for item, history, case in zip(rescue_check.cases(), records, inputs, strict=True):
        key, base, old, target = item
        row = cache.get(key) or check(key, base, cfg, old)
        verify_action(row, history, case)
        if old is not None:
            merged = rescue_check.grid(old, base.spec.window_grid)
            row.update(reverted_exact=old == target, merged_exact=merged == target,
                       merged=repair.score(target, merged, [], cfg),
                       visible=sheet_svg(old, cfg) != sheet_svg(merged, cfg))
        rows.append(row)
        with checkpoint.open("a") as f:
            print(json.dumps(row), file=f)
        print(key, row["program"]["ok"], row["actions"], row["rollback"]["ok"], flush=True)
    (ledger.OUT/"recovery.json").write_text(json.dumps(rows, ensure_ascii=False))


if __name__ == "__main__":
    main()
