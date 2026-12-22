"""Run GF8.9 with composition screened before a step, recommendations after it."""

import functools
import json
from pathlib import Path

import torch

from tools.hybrid.gf88 import network, policy, second
from tools.hybrid.gf89 import compare

ROOT = Path("outputs/gf810")


def attempt(base, actions, target, choose):
    available = {a["code"]: a for a in actions if not a["issues"]}
    menu = {k: a["x"] for k, a in available.items()}

    def engine(code):
        response = available[code]["result"]
        if response["ok"]:
            lost = [
                i + 1
                for i, (before, after) in enumerate(
                    zip(base["flags"], response["flags"], strict=True)
                )
                if before is not False and after is False
            ]
            if lost:
                return dict(ok=False, reason=f"Новые замечания по правилам {lost}")
        return response

    if not menu:
        raise ValueError("Missing garden fallback")
    steps = policy.play(base, menu, target, choose, engine, budget=min(len(menu), policy.BUDGET))
    return dict(
        pick=steps[-1].pick,
        **steps[-1].value._asdict(),
        trace=[dict(code=s.code, reason=s.reason) for s in steps],
    )


def main():
    torch.set_num_threads(1)
    choose = compare.filtered(functools.partial(second.propose, first=network.controller()))
    tasks = []
    for path in sorted((ROOT / "menu").glob("*.json")):
        row = json.loads(path.read_text())
        old = json.loads((ROOT / "rows" / path.name).read_text())
        short = [a for a in row["actions"] if a["code"] < 100]
        for task in old["picks"]:
            target = task["target"]
            prior = attempt(row["base"], short, target, choose)
            extra = attempt(row["base"], row["actions"], target, choose) if row["hard"] else prior
            tasks.append(
                dict(
                    id=row["id"],
                    target=target,
                    hard=row["hard"],
                    previous=task["old"],
                    after=task["safe"],
                    before=prior,
                    extended=extra,
                )
            )
    if len({(d["id"], d["target"]) for d in tasks}) != 447:
        raise ValueError("Incomplete series")
    for group in (tasks, [d for d in tasks if d["hard"]]):
        for key in ("previous", "after", "before", "extended"):
            runs = [d[key] for d in group]
            print(
                len(runs),
                key,
                sum(r["s"] == 100 for r in runs),
                *(round(sum(r[k] for r in runs) / len(runs), 2) for k in ("s", "a")),
            )
    (ROOT / "decisions.json").write_text(json.dumps(tasks, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
