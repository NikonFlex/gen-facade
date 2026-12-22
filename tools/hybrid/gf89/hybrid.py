"""Exploratory screen before the previous fallback policy."""

import functools
import json

import torch

from tools.hybrid.gf88 import network, second
from tools.hybrid.gf89 import compare, learn


def main():
    torch.set_num_threads(1)
    choose = compare.filtered(functools.partial(second.propose, first=network.controller()))
    for group in ("original", "extra", "reserve"):
        tasks = json.loads((learn.ROOT / (group + ".json")).read_text())
        runs = []
        for d in tasks:
            row = json.loads((learn.ROOT / "rows" / (d["house"] + ".json")).read_text())
            result = compare.episode(row, d["target"], choose)
            runs.append(dict(house=d["house"], target=d["target"], **result))
        print(group, compare.summary(runs), flush=True)
        (learn.ROOT / (group + "-hybrid.json")).write_text(
            json.dumps(runs, ensure_ascii=False) + "\n"
        )


if __name__ == "__main__":
    main()
