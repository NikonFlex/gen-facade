"""One causal target per distinct successful Teacher design on disjoint training houses."""

import json
from collections import Counter

from tools.hybrid.gf861.v2.analysis.results import ROOT, TRAIN, read

BASE = ROOT / "distill"


def dialogue(row):
    if row["split"] != TRAIN or not row["house"].startswith("u"):
        raise ValueError("Held-out data")
    previous = row["history"]
    if len(previous) != (row["round"] - 1) * 3:
        raise ValueError("Wrong feedback length")
    prefix, sep, _ = row["prompt"].rpartition("\nReturn exactly ")
    if not sep:
        raise ValueError("Unexpected prompt format")
    target = row["patch"]
    if target:
        parent = target["base"]
        if not 1 <= parent <= len(previous):
            raise ValueError("Unavailable parent")
        old = previous[parent - 1]["dsl"]
        if {**old, **target["changes"]} != row["dsl"]:
            raise ValueError("Patch does not produce this program")
        request = 'Return one JSON patch {"base":integer,"changes":object} replacing 1 to 4 keys.'
    else:
        if previous:
            raise ValueError("Missing patch")
        target = row["dsl"]
        request = "Return one complete program JSON object."
    return [
        {"role": "user", "content": prefix + "\n" + request},
        {
            "role": "assistant",
            "content": json.dumps(target, separators=(",", ":"), ensure_ascii=False),
        },
    ]


def export():
    audit = read(BASE / "contours.json")["audit"]
    seen = set()
    counts = Counter()
    with (BASE / "sft.jsonl").open("w") as out, (BASE / "valid-train.jsonl").open() as stream:
        for line in stream:
            row = json.loads(line)
            p = audit[row["house"]]["strict_vs_tests"]
            if p["near"] or p["coarse"] or p["distance"] <= 0.05:
                raise ValueError("Close to the test set")
            patch = row["patch"]
            if patch and row["history"][patch["base"] - 1]["dsl"] == row["dsl"]:
                continue
            key = row["house"], row["brief"], bool(patch), row["svg_sha256"]
            if key in seen:
                continue
            seen.add(key)
            counts["patch" if patch else "program"] += 1
            print(json.dumps({"messages": dialogue(row)}, ensure_ascii=False), file=out)
    print(counts)


if __name__ == "__main__":
    export()
