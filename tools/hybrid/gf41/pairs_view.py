"""Данные для сравнения перефразировок, только после закрытого прогона."""
import json
from pathlib import Path

from tools.hybrid.gf41 import paired, replay


def main():
    gold = paired.freeze()
    output = {"report": json.loads((replay.OUT/"paired.json").read_text()), "methods": {}}
    for arm in ("base", "plain", "rule", "short", "rich"):
        results = []
        for k, version in enumerate(paired.VERSIONS):
            scenes = [[(r[k], r[2]) for r in d] for d in gold]
            name = "plain" if arm == "plain" else "greedy"
            file = Path("outputs/paired/series")/arm/version/f"{name}.json"
            records = None if arm == "rule" else json.loads(file.read_text())
            rows = replay.evaluate(name, records, scenes)
            results.append(rows)
        output["methods"][arm] = results
        a, b = results
        diffs = [(x, y) for x, y in zip(sum(a, []), sum(b, []), strict=True)
                 if x["exact"] != y["exact"]]
        print(arm, "asymmetric", len(diffs), "different context",
              sum(x["before"] != y["before"] for x, y in diffs))
    Path("outputs/site/pairs-control.json").write_text(json.dumps(output, ensure_ascii=False))


if __name__ == "__main__":
    main()
