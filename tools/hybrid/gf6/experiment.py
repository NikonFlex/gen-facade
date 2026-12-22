"""Plan before evaluation. Each policy sees only its own past through Run."""

import argparse
import hashlib
from pathlib import Path
from time import perf_counter

from . import controls
from .pilot import OUT, STEPS, Engine, Run, atomic, choose, decision, read

HERE = Path(__file__).parent
LOCK = OUT / "frozen.json"
PRIMARY = 12


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def llm_run(base, simulate, ask, blind):
    run = Run(base)
    for _ in range(STEPS):
        prompt = run.prompt(blind)
        logits = ask(prompt)
        a = choose(logits, run.used)
        run.observe(a, simulate(run.path + [a]), prompt=prompt, logits=logits)
    return run.history


def control_run(base, simulate, order):
    run = Run(base)
    for i in range(STEPS):
        a = decision(run) if order is None else order[i]
        run.observe(a, simulate(run.path + [a]))
    return run.history


def plan():
    if LOCK.exists() or (OUT / "traces").exists():
        raise FileExistsError("Experiment already started")
    files = [
        OUT / "index.json",
        OUT / "network.pt",
        OUT / "fit.json",
        Path("docs/hybrid/gf6/protocol.md"),
        *(
            HERE / n
            for n in (
                "pilot.py",
                "experiment.py",
                "controls.py",
                "qwen.py",
                "primitives.mjs",
                "engine.mjs",
            )
        ),
    ]
    start = perf_counter()
    with Engine() as engine:
        for home in read(OUT / "index.json")["test"]:
            path = OUT / "planned" / (home["id"] + ".json")
            files.append(path)
            if path.exists():
                continue
            base = engine.query(home, [])
            orders = controls.fixed_orders(base)
            atomic(path, dict(base=base, orders=orders))
            print(home["id"], "planned", flush=True)
    atomic(LOCK, dict(files={str(p): sha(p) for p in files}, seconds=perf_counter() - start))


def verify():
    manifest = read(LOCK)
    for f, value in manifest["files"].items():
        if sha(Path(f)) != value:
            raise ValueError(f"Frozen file changed: {f}")


def run_house(home, engine, policy, plan):
    start = perf_counter()
    base = plan["base"]
    cache, prompts = {}, {}

    def simulate(path):
        key = tuple(path)
        if key not in cache:
            cache[key] = engine.query(home, path)
        return cache[key]

    def ask(prompt):
        if prompt not in prompts:
            begin = perf_counter()
            logits = policy.logits([prompt])[0]
            prompts[prompt] = dict(logits=logits, seconds=perf_counter() - begin)
        return prompts[prompt]["logits"]

    runs = {n: llm_run(base, simulate, ask, blind=n == "blind") for n in ("agent", "blind")}
    for name, order in dict(rules=None, **plan["orders"]).items():
        runs[name] = control_run(base, simulate, order)
    return dict(
        id=home["id"],
        base=base,
        runs=runs,
        seconds=perf_counter() - start,
        calls=len(cache),
        inference=[v["seconds"] for v in prompts.values()],
    )


def evaluate(count):
    from .qwen import QwenPolicy

    verify()
    targets = read(OUT / "index.json")["test"][:count]
    pending = [h for h in targets if not (OUT / "traces" / (h["id"] + ".json")).exists()]
    if not pending:
        return
    start = perf_counter()
    policy = QwenPolicy()
    print("loaded", perf_counter() - start, flush=True)
    with Engine() as engine:
        for home in pending:
            name = home["id"] + ".json"
            src = read(OUT / "planned" / name)
            data = run_house(home, engine, policy, src)
            atomic(OUT / "traces" / name, data)
            print(home["id"], round(data["seconds"], 2), data["calls"], flush=True)
    verify()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("task", choices=["plan", "primary", "all"])
    cmd = parser.parse_args().task
    if cmd == "plan":
        plan()
    else:
        evaluate(PRIMARY if cmd == "primary" else 48)


if __name__ == "__main__":
    main()
