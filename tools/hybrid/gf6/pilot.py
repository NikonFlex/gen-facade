"""Constrained three-decision facade agent. One engine call per decision."""

import json
import math
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from time import perf_counter

from tools.hybrid.gf5.budget import components, read, save

OUT = Path("outputs/gf6")
STEPS = 3
ACTIONS = range(10)
EPS = 1e-6
PROMPT = """Maximize living daylight and reduce bedroom street views equally.
Window edits in cm from ORIGINAL, replace same field:
0/1/2 widen living +30/20/10; 3/4/5/6 move bedroom -40/+40/-20/+20;
7/8 move living -20/+20; 9 widen one living +10.
Start {lux} lux, {rays} views. Bedroom shift margins cm for 3/4: {left}/{right}.
Avoid risky edits: {risk}.
Tried (keep best): {past}.
Pick one untried digit:"""


def score(base, result):
    return 100 * components(base, result)["balance"]


def choose(logits, used):
    if len(logits) != len(ACTIONS) or not all(map(math.isfinite, logits)):
        raise ValueError("Invalid digit scores")
    return max((i for i in ACTIONS if i not in used), key=logits.__getitem__)


def message(step, blind):
    prefix = f"{step['action']}="
    if blind:
        return prefix + "hidden"
    if not step["ok"]:
        return prefix + "rejected " + step["reason"][:50]
    r = step["result"]
    state = "kept" if step["accepted"] else "undone"
    return prefix + f"{state} {r['living']:.0f}lux {r['privateRays']}views"


@dataclass
class Run:
    base: dict
    history: list = field(default_factory=list)
    score: float = 0.0

    @property
    def path(self):
        return [s["action"] for s in self.history if s["accepted"]]

    @property
    def used(self):
        return [s["action"] for s in self.history]

    @property
    def current(self):
        return next((s for s in reversed(self.history) if s["accepted"]), self.base)

    def prompt(self, blind):
        r = self.base["result"]
        risks = [str(m["id"]) for m in self.base["menu"] if m["risk"]]
        return PROMPT.format(
            lux=round(r["living"]),
            rays=r["privateRays"],
            risk=",".join(risks) or "none",
            left=round(self.base["menu"][3]["margin"]),
            right=round(self.base["menu"][4]["margin"]),
            past="; ".join(message(s, blind) for s in self.history) or "none",
        )

    def observe(self, action, response, **info):
        if len(self.history) >= STEPS or action not in ACTIONS or action in self.used:
            raise ValueError("Invalid action or exhausted budget")
        value = score(self.base["result"], response["result"]) if response["ok"] else None
        keep = value is not None and value > self.score + EPS
        if keep:
            self.score = value
        step = dict(response, action=action, accepted=keep, value=value, score=self.score, **info)
        if not keep:
            step.pop("project", None)
            step.pop("menu", None)
        self.history.append(step)


def decision(run):
    """Try maximum widening, then alternate bedroom sides, then living shifts."""
    menu = run.current["menu"]
    widened = any(a in (0, 1, 2, 9) for a in run.path)
    visible = run.current["result"]["privateRays"] > 0
    shifts = [3, 4, 5, 6]
    failed = [a for a in run.used if a in shifts and a not in run.path]
    if failed:
        # After unsuccessful displacement, explore the opposite side first.
        shifts.sort(key=lambda i: i % 2 == failed[-1] % 2)
    else:
        shifts.sort(key=lambda i: (i >= 5, -menu[i]["margin"]))
    widen = [0, 1, 2, 9]
    order = ([] if widened else widen) + (shifts if visible else []) + [7, 8]
    order += [i for i in ACTIONS if i not in order]
    choices = (i for i in order if i not in run.used)
    return min(choices, key=lambda a: menu[a]["risk"])


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".partial")
    save(tmp, data)
    tmp.replace(path)


class Engine:
    """A single interpreter owns the scene. Broken IO aborts the experiment."""

    def __init__(self):
        node = shutil.which("node")
        if not node:
            raise FileNotFoundError("node")
        self.proc = subprocess.Popen(  # noqa: S603 - fixed entrypoint without shell
            [node, Path(__file__).with_name("engine.mjs")],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )

    def __enter__(self):
        return self

    def __exit__(self, kind, value, trace):
        self.proc.stdin.close()
        if self.proc.wait(timeout=20) and not kind:
            raise RuntimeError("Scene process failed")

    def query(self, home, edits):
        start = perf_counter()
        q = dict(id=home["id"], dir=home["dir"], edits=edits)
        print(json.dumps(q), file=self.proc.stdin, flush=True)
        s = self.proc.stdout.readline()
        if not s:
            raise RuntimeError(f"Lost engine for {q}")
        reply = json.loads(s)
        if reply["ok"]:
            if [m["id"] for m in reply["menu"]] != list(ACTIONS):
                raise ValueError("Broken menu")
        elif not edits:
            raise ValueError(reply)
        return dict(reply, seconds=perf_counter() - start)


def cohort():
    from tools.hybrid.gf5 import confirm

    refs = read(Path("outputs/series441/index.json"))
    test = []
    for i in range(1, 49):
        item, meta, _ = confirm.cohort.house((OUT / "series461").resolve(), "test", i)
        test.append(dict(item, **meta, distance=confirm.distance(item, refs)))
    keys = sorted({h["cell"] for h in test})
    primary = [
        min((h for h in test if h["cell"] == k), key=lambda h: (-h["distance"], h["id"]))
        for k in keys
    ]
    if len(primary) != 12:
        raise ValueError("Missing cell")
    atomic(
        OUT / "index.json",
        dict(
            train=[dict(h, split="train") for h in refs],
            test=primary + [h for h in test if h not in primary],
        ),
    )
    print([(h["id"], round(h["distance"], 3)) for h in primary])


if __name__ == "__main__":
    cohort()
