"""Call the engine online. Compare decisions and measurements only after each run."""

import argparse
import json
import shutil
import subprocess
from pathlib import Path

import torch

from tools.hybrid.gf88 import live, policy
from tools.hybrid.gf89 import compare, learn


def verify(actual, recorded, row):
    expected = {a["code"]: a["result"] for a in row["actions"]}
    if actual["house"] != row["id"] or actual["base"] != row["base"]:
        raise ValueError("Wrong house")
    steps = [s["code"] for s in recorded["trace"]]
    if actual["steps"] != steps or actual["answers"] != {k: expected[k] for k in steps}:
        raise ValueError("Changed decision or measurement")
    if any(actual[k] != recorded[k] for k in ("pick", "s", "a", "new")):
        raise ValueError("Changed winner")


def main():
    torch.set_num_threads(1)
    parser = argparse.ArgumentParser()
    parser.add_argument("--hybrid", action="store_true")
    hybrid = parser.parse_args().hybrid
    methods = compare.methods()
    if hybrid:
        methods["hybrid"] = compare.filtered(methods["switch"])
    cmd = [shutil.which("node"), str(Path(__file__).with_suffix(".mjs"))]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as child:  # noqa: S603

        def ask(data):
            child.stdin.write(json.dumps(data) + "\n")
            child.stdin.flush()
            return json.loads(child.stdout.readline())

        try:
            for group in ("original", "reserve"):
                suffix = "-hybrid.json" if hybrid else ".json"
                tasks = json.loads((learn.ROOT / (group + suffix)).read_text())
                for d in tasks:
                    hid = d["house"]
                    if group == "original" and hid not in ("481-h12", "461-h22"):
                        continue
                    for method in ("hybrid",) if hybrid else ("detail", "filtered", "combined"):
                        actual = live.interact(ask, hid, d["target"], methods[method])
                        row = json.loads((learn.ROOT / "rows" / (hid + ".json")).read_text())
                        verify(actual, d if hybrid else d["runs"][method], row)
                        if len(actual["steps"]) != policy.BUDGET:
                            raise ValueError("Wrong budget")
                        print(
                            json.dumps(dict(method=method, **actual), ensure_ascii=False),
                            flush=True,
                        )
        finally:
            child.stdin.close()
    if child.returncode:
        raise RuntimeError("Engine failed")


if __name__ == "__main__":
    main()
