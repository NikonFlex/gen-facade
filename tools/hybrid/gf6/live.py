"""One real three-step run on a Studio 3.7 house directory, without a test panel."""

import argparse
from pathlib import Path

from .experiment import llm_run
from .pilot import Engine, atomic, read


def optimize(home_dir, policy, output):
    if output.exists():
        raise FileExistsError(output)
    meta = read(home_dir / "card.json")
    home = dict(id=meta["id"], dir=str(home_dir.resolve()))
    with Engine() as engine:
        base = engine.query(home, [])
        labels = base["menu"]

        def apply(path):
            label = labels[path[-1]]["label"]
            print(label, flush=True)
            response = engine.query(home, path)
            if response["ok"]:
                r = response["result"]
                print("Проба", round(r["living"], 1), "лк, лучей", r["privateRays"], flush=True)
            else:
                print("Отказ", response["reason"], flush=True)
            return response

        steps = llm_run(base, apply, lambda prompt: policy.logits([prompt])[0], blind=False)
    chosen = next((s for s in reversed(steps) if s["accepted"]), base)
    output.mkdir(parents=True)
    atomic(output / "project.json", chosen["project"])
    atomic(output / "trace.json", dict(base=base, steps=steps))
    print(
        "Сохранены действия",
        [s["action"] for s in steps if s["accepted"]],
        "балл",
        steps[-1]["score"],
    )


def main():
    from .qwen import QwenPolicy

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("house", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    optimize(args.house, QwenPolicy(), args.destination)


if __name__ == "__main__":
    main()
