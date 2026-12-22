"""Свежий контроль 431000 без обучения. Три декодирования в каждом режиме."""
import json
from pathlib import Path

from genfacade import config
from genfacade.schema import Mode
from genfacade.train import evaluate, tokens
from tools.hybrid.gf40 import catalogue, transfer
from tools.hybrid.gf41 import combo, combo_axes, combo_order, combo_stats, confirm, ledger

OUT = Path("outputs/check431")
ROOT = Path("outputs/final431/external")


def freeze():
    return confirm.freeze(ROOT, OUT, "r4-", [("confirm/external", confirm.OUT/"manifest.json")])


def decode(samples, cfg):
    old = ledger.OUT, ledger.ARMS, ledger.WEIGHTS
    try:
        ledger.OUT = OUT
        ledger.ARMS = ("adapted",)
        ledger.WEIGHTS = (old[2][1],)
        ledger.decode(samples, cfg)
    finally:
        ledger.OUT, ledger.ARMS, ledger.WEIGHTS = old


def read_runs(samples):
    for seed in transfer.SEEDS:
        batch = [r for f in OUT.glob(f"adapted-{seed}-*.json") for r in json.loads(f.read_text())]
        values = {(r["id"], Mode(r["mode"])): r["answer"] for r in batch}
        if len(values) != len(batch) or set(values) != {(k, m) for k in samples for m in Mode}:
            raise ValueError(seed)
        yield values


def evaluate_all(samples, cfg):
    runs = list(read_runs(samples))
    ctx = cfg, catalogue.catalogue(transfer.strict(catalogue.ROOT)), tokens.vocabulary(cfg)
    rows = []
    for uid, sample in samples.items():
        for mode in Mode:
            target = sample.sheet
            case = evaluate.Case(uid, mode, [], [], evaluate._as_input(target, mode))
            answers = [r[uid, mode] for r in runs]
            record = combo.compare(case, answers, target, ctx)
            row = dict(group="431000", uid=uid, mode=mode, **record)
            row["physical"] = [combo_axes.inspect(evaluate.judge(a, case, ctx[2], cfg).sheet,
                                                  row, i, cfg.checks)
                               for i, a in enumerate(answers)]
            rows.append(row)
            (OUT/"rows.part").write_text(json.dumps(rows, ensure_ascii=False))
            print(uid, mode, flush=True)
    (OUT/"rows.part").replace(OUT/"rows.json")
    return rows


def summarize(rows):
    stats = {}
    for mode in Mode:
        group = [r for r in rows if r["mode"] == mode]
        metrics = combo_stats.collect(group, mode)
        metrics["order"] = combo_order.inspect(group)
        metrics["physical"] = {k: list(map(sum, zip(
            *(s[k] for r in group for s in r["physical"]), strict=True)))
            for k in ("before", "after")}
        metrics["locks"] = sum(s["equal"] for r in group for s in r["physical"])
        stats[mode] = metrics
    for ctrl in ("rule", "table"):
        stats["vs_"+ctrl] = combo_stats.compare(rows, ctrl)
    (OUT/"summary.json").write_text(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    cfg = config.load()
    samples = freeze()
    decode(samples, cfg)
    path = OUT/"rows.json"
    summarize(json.loads(path.read_text()) if path.exists() else evaluate_all(samples, cfg))
