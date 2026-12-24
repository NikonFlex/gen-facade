"""Fixed training subset under resource constraints."""

import json
from collections import Counter
from pathlib import Path

ROOT = Path("outputs/gf861-v3")


def main():
    houses = json.loads((ROOT / "training.json").read_bytes())["houses"]
    counts = Counter()
    chosen = []
    for h in houses:
        if counts[h["outline"]] < 12:
            chosen.append(h)
            counts[h["outline"]] += 1
    if len(chosen) != 48:
        raise ValueError(counts)
    (ROOT / "mini.json").write_text(json.dumps({"houses": chosen}, ensure_ascii=False))


if __name__ == "__main__":
    main()
