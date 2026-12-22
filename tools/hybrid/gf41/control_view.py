"""Сводка галереи только из измерений, без чертежей и ответов ручных домов."""
import json

from tools.hybrid.gf41 import combo, final_control


def summary(rows, arm):
    control = arm in rows[0]["controls"]
    if control:
        records = [r["controls"][arm] for r in rows]
    else:
        records = [s for r in rows for s in r["arms"][arm]["stats"]]
    result = {k: list(map(sum, zip(*(s[k] for s in records), strict=True)))
              for k in ("window", "strict")}
    valid = sum(not r["errors"] for r in records)
    unique = valid if control else sum(r["arms"][arm]["diversity"][1] for r in rows)
    return dict(result, valid=valid, total=len(records), unique=unique)


def build():
    rows = json.loads(combo.OUT.read_text())
    rows.extend(json.loads(combo.OUT.with_name("combo411.json").read_text()))
    physical = json.loads(combo.OUT.with_name("combo-axes.json").read_text())
    fresh = json.loads((final_control.OUT/"rows.json").read_text())
    rows.extend(fresh)
    physical.extend(s for r in fresh for s in r["physical"])
    data = {}
    for group, mode in sorted({(r["group"], r["mode"]) for r in rows}):
        parts = [r for r in rows if r["group"] == group and r["mode"] == mode]
        pairs = [r for r in physical if r["group"] == group and r["mode"] == mode]
        if len(pairs) != 3*len(parts):
            raise ValueError(group)
        arms = [*parts[0]["controls"], "base", "axes", "hybrid"]
        counts = {k: list(map(sum, zip(*(s[k] for s in pairs), strict=True)))
                  for k in ("before", "after")}
        data.setdefault(group, {})[mode] = dict(
            n=len(parts), counts=counts, methods={k: summary(parts, k) for k in arms})
    dest = combo.OUT.parent.parent/"site"/"control.json"
    dest.write_text(json.dumps(data))


if __name__ == "__main__":
    build()
