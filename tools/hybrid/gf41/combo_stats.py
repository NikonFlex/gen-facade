"""Парная оценка по домам. Включает невалидные попытки."""
import json

from tools.hybrid.gf41 import combo, heights, summary


def collect(rows, name):
    methods = {}
    for arm in ("base", "axes", "hybrid"):
        items = [r["arms"][arm] for r in rows]
        methods[arm] = [s for a in items for s in a["stats"]]
        methods[arm+"_first"] = [a["stats"][0] for a in items]
        methods[arm+"_pick"] = [a["stats"][a["pick"]] for a in items]
    for key in rows[0]["controls"]:
        methods[key] = [r["controls"][key] for r in rows]
    print(name, "откаты", sum(sum(r["rejected"]) for r in rows))
    result = {}
    for arm, scores in methods.items():
        counts = {k: list(map(sum, zip(*(s[k] for s in scores), strict=True)))
                  for k in ("window", "strict", "door", "first", "second", "axes")}
        valid = sum(not s["errors"] for s in scores)
        diversity = [r["arms"][arm]["diversity"][1] for r in rows if arm in r["arms"]]
        result[arm] = dict(counts=counts, valid=valid, n=len(scores), unique=diversity)
        print(arm, *[round(heights.f1(counts[k]), 4) for k in ("window", "strict", "door")],
              valid, counts["axes"], sum(diversity), diversity.count(3))
    return result


def compare(rows, control):
    values = []
    for r in rows:
        for i in range(3):
            values.append(dict(id=r["uid"], mode=r["mode"], seed=i,
                               initial=r["arms"]["base"]["stats"][i],
                               adapted=r["arms"]["hybrid"]["stats"][i],
                               rule=r["controls"].get(control, r["controls"]["rule"])))
    return summary.exam()(values)


def main():
    data = json.loads(combo.OUT.read_text())
    output = {}
    data.extend(json.loads(combo.OUT.with_name("combo411.json").read_text()))
    for group in ("421000", "val", "411000"):
        rows = [r for r in data if r["group"] == group]
        part = {}
        for mode in ("with_openings", "blind"):
            part[mode] = collect([r for r in rows if r["mode"] == mode], group+" "+mode)
        for ctrl in ("rule", "table"):
            part["vs_"+ctrl] = compare(rows, ctrl)
        output[group] = part
    combo.OUT.with_name("combo-stats.json").write_text(json.dumps(output))


if __name__ == "__main__":
    main()
