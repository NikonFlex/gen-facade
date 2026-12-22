"""Проверка полномочий операции отделки, включая отрицательные контроли."""
import json
from collections import Counter

from genfacade import config
from genfacade.datasets import store
from genfacade.schema import Mode, Source
from genfacade.train import evaluate
from tools import dev_measure
from tools import facadebench_defects as defects
from tools.hybrid.gf41.ledger import OUT, ROOT


def protected(sheet):
    return [(f["side"], [(e.get("id"), e["cls"], e.get("parent"), e.get("floor"),
                          e["x_m"], e["y_m"], e["w_m"], e["h_m"]) for e in f["elements"]],
             [z for z in f["zones"] if z["role"] != "accent"]) for f in sheet["facades"]]


def main():
    cfg = config.load()
    rows = []
    for uid in json.loads((OUT/"manifest.json").read_text())["ids"]:
        target = store.read(ROOT, Source.SYNTHETIC, uid[3:]).sheet
        bare = evaluate._as_input(target, Mode.WITH_OPENINGS)
        task = dev_measure.task(bare, Mode.WITH_OPENINGS).model_dump(exclude_defaults=True)
        origin = target.model_dump(mode="json")
        for kind in (None, *defects.DefectKind):
            raw = defects.inject(origin, kind) if kind else origin
            if raw is None:
                continue
            bench, _ = defects.classify_facadebench(raw, task)
            card, _ = defects.classify_card(raw, bare, cfg)
            rows.append(dict(uid=uid, kind=kind, bench=bench, card=card,
                             changed=protected(raw) != protected(origin)))
    print(Counter((r["kind"], r["bench"], r["card"], r["changed"]) for r in rows))
    (OUT/"delta.json").write_text(json.dumps(rows))


if __name__ == "__main__":
    main()
