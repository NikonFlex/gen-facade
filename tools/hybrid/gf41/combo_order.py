"""Эффект порядка отбора и замены высот по тем же трём прогнозам."""
import json
from collections import Counter

from tools.hybrid.gf41 import combo, heights, summary


def choose(row, selector):
    arms = row["arms"]
    return arms["hybrid"]["stats"][arms[selector]["pick"]]


def pooled(scores, metric="window"):
    return heights.f1(list(map(sum, zip(*(s[metric] for s in scores), strict=True))))


def difference(rows):
    return pooled([choose(r, "base") for r in rows])-pooled([choose(r, "hybrid") for r in rows])


def inspect(rows):
    counts = Counter()
    for r in rows:
        a = r["arms"]
        counts["changed"] += a["base"]["pick"] != a["hybrid"]["pick"]
        counts["trials"] += 3
        counts["axes_changed"] += sum(x != y for x, y in zip(
            a["base"]["stats"], a["axes"]["stats"], strict=True))
        counts["one_floor"] += r["floors"] == 1
        counts["single"] += a["hybrid"]["diversity"][1] == 1
        counts["single_valid3"] += a["hybrid"]["diversity"] == [3, 1]
        counts["single_one_floor"] += r["floors"] == 1 and a["hybrid"]["diversity"][1] == 1
    omit = {r["uid"]: difference(rows[:i]+rows[i+1:]) for i, r in enumerate(rows)}
    return dict(counts=counts, delta=difference(rows), omit=omit,
                strict=pooled([choose(r, "base") for r in rows], "strict"))


def report():
    data = json.loads(combo.OUT.read_text())
    data.extend(json.loads(combo.OUT.with_name("combo411.json").read_text()))
    output = {}
    for group in ("411000", "421000", "val"):
        rows = [r for r in data if r["group"] == group]
        controls = [dict(id=r["uid"], mode=r["mode"], initial=choose(r, "hybrid"),
                         adapted=choose(r, "base"), rule=r["controls"]["rule"]) for r in rows]
        stats = summary.exam()(controls)
        for mode, value in stats.items():
            subset = [r for r in rows if r["mode"] == mode]
            check = inspect(subset)
            value.update(check)
            print(group, mode, value["adapted"]["window"], value["initial"]["window"],
                  value["vs_initial"]["window"], min(check["omit"].values()),
                  max(check["omit"].values()), check["counts"])
        output[group] = stats
    combo.OUT.with_name("combo-order.json").write_text(json.dumps(output))


if __name__ == "__main__":
    report()
