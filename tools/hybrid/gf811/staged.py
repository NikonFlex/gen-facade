"""Exploratory policy with a limited scope first, then agreed linked changes."""

import functools
import json
import shutil
import subprocess
from pathlib import Path

import torch

from tools.hybrid.gf88 import network, policy, second
from tools.hybrid.gf89 import compare
from tools.hybrid.gf811.experiment import ROOT


def decide(base, actions, target, choose, engine):
    allowed = {a["code"]: a for a in actions if "linked" in a["modes"]}
    menu = {k: a["x"] for k, a in allowed.items()}
    history = []
    best = policy.value(base, base, target)
    pick = 0
    size = 0
    trace = []
    for i in range(policy.BUDGET):
        if not menu or best.s >= 100:
            break
        local = {k: x for k, x in menu.items() if k != 5 and "living" in allowed[k]["modes"]}
        old = {k: x for k, x in local.items() if "prior" in allowed[k]["modes"]}
        if i < 2 and local:
            choices = old or local
        else:
            choices = menu
        code = choose(base, choices, target, history)
        if code not in choices:
            raise ValueError("Invalid choice")
        x = menu.pop(code)
        t, flags = engine(code)
        result = policy.value(base, t, target)
        if result and (result.new or flags):
            t = dict(ok=False, reason="декор" if flags else "рекомендации")
            result = None
        change = x["delta"] + x["shift"]
        if result and (result.s, result.a, -change) > (best.s, best.a, -size):
            pick, best, size = code, result, change
        history.append((code, x, t))
        trace.append(dict(code=code, reason=t.get("reason", "")))
    return dict(
        pick=pick, **best._asdict(), trace=trace, outside=allowed.get(pick, {}).get("outside", [])
    )


def run(doc, flags, choose, worker):
    extra = {}
    actions = {a["code"]: a for a in doc["actions"]}

    def engine(code):
        key = str(code)
        if key in doc["replies"]:
            t = doc["replies"][key]
            v = policy.value(doc["base"], t, 5)
            if v and not v.new and key not in flags:
                raise ValueError("Missing visual check")
            return t, flags.get(key, [])
        if key not in extra:
            req = dict(
                id=doc["id"],
                code=code,
                coords=actions[code]["x"]["coords"],
                base=doc["base"]["hash"],
            )
            worker.stdin.write(json.dumps(req) + "\n")
            worker.stdin.flush()
            extra[key] = json.loads(worker.stdout.readline())
        return extra[key]

    jobs = {str(t): decide(doc["base"], doc["actions"], t, choose, engine) for t in policy.TARGETS}
    return dict(id=doc["id"], jobs=jobs, extra=extra)


def main():
    torch.set_num_threads(1)
    choose = compare.filtered(functools.partial(second.propose, first=network.controller()))
    out = ROOT / "staged"
    out.mkdir(exist_ok=True)
    cmd = [shutil.which("node"), str(Path(__file__).with_name("extra.mjs"))]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as worker:  # noqa: S603
        try:
            for p in sorted((ROOT / "rows").glob("*.json"), reverse=True):
                flags = json.loads((ROOT / "audit" / p.name).read_text())["flags"]
                result = run(json.loads(p.read_text()), flags, choose, worker)
                (out / p.name).write_text(json.dumps(result, ensure_ascii=False) + "\n")
        finally:
            worker.stdin.close()
    if worker.returncode:
        raise RuntimeError("Engine failed")


if __name__ == "__main__":
    main()
