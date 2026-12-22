"""GF8.11. Only the engine callback returns the measurement of a proposed edit."""

import argparse
import functools
import json
import shutil
import subprocess
from pathlib import Path

import torch

from tools.hybrid.gf88 import network, policy, second
from tools.hybrid.gf89 import compare

ROOT = Path("outputs/gf811")
MODES = ("prior", "living", "linked", "review")


def trial(base, actions, mode, target, choose, engine):
    allowed = {a["code"]: a for a in actions if mode in a["modes"]}
    if 5 not in allowed:
        raise ValueError("No garden fallback")
    menu = {k: a["x"] for k, a in allowed.items()}

    def check(code):
        response = engine(code)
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

    steps = policy.play(base, menu, target, choose, check, budget=min(len(menu), policy.BUDGET))
    winner = steps[-1]
    chosen = allowed.get(winner.pick, {})
    return dict(
        pick=winner.pick,
        **winner.value._asdict(),
        outside=chosen.get("outside", []),
        pending=bool(chosen.get("issues")),
        trace=[dict(code=s.code, reason=s.reason) for s in steps],
    )


def run_house(hid, ask, choose):
    start = ask(dict(id=hid))
    if hid != start["id"]:
        raise ValueError(hid)
    replies = {}

    def engine(code):
        if code not in replies:
            replies[code] = ask(dict(code=code))
        return replies[code]

    jobs = []
    for target in policy.TARGETS:
        results = {
            mode: trial(start["base"], start["actions"], mode, target, choose, engine)
            for mode in MODES
        }
        jobs.append(dict(target=target, runs=results))
    return dict(**start, replies=replies, jobs=jobs)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("part", nargs="?", type=int, default=0)
    parser.add_argument("total", nargs="?", type=int, default=1)
    args = parser.parse_args()
    torch.set_num_threads(1)
    choose = compare.filtered(functools.partial(second.propose, first=network.controller()))
    out = ROOT / "rows"
    out.mkdir(exist_ok=True, parents=True)
    cmd = [shutil.which("node"), str(Path(__file__).with_name("worker.mjs"))]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as child:  # noqa: S603

        def ask(data):
            child.stdin.write(json.dumps(data) + "\n")
            child.stdin.flush()
            return json.loads(child.stdout.readline())

        try:
            houses = json.loads(child.stdout.readline())
            for hid in houses[args.part :: args.total]:
                path = out / (hid + ".json")
                if path.exists():
                    continue
                doc = run_house(hid, ask, choose)
                temp = path.with_suffix(".tmp")
                temp.write_text(json.dumps(doc, ensure_ascii=False) + "\n")
                temp.replace(path)
                print(hid, len(doc["actions"]), len(doc["replies"]), flush=True)
        finally:
            child.stdin.close()
    if child.returncode:
        raise RuntimeError("Engine failed")


if __name__ == "__main__":
    main()
