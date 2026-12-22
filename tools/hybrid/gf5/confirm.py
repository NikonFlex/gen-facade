"""Fresh series. Separate plan and score steps, keeping the original models immutable."""

import hashlib
import shutil
import sys
from pathlib import Path

from . import budget, cohort, learn, report
from .budget import OUT, read, save

FRESH = OUT / "series441"
LOCK = FRESH / "orders.sha.json"


def verify(root, manifest):
    for name, digest in manifest.items():
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Изменён вход {name}")


def blind(root, keys):
    for key in keys:
        if (root / "rows" / f"{key}.json").exists():
            raise FileExistsError(key)


def distance(item, refs):
    home = Path(item["dir"])
    ring = read(home / "plan.json")["pts"]
    others = (read(Path(h["dir"]) / "plan.json")["pts"] for h in refs)
    return min(d for p in others if (d := cohort.split._distance(ring, p)) is not None)


def source():
    new = [cohort.house(FRESH.resolve(), "test", i)[0] for i in range(1, 49)]
    refs = read(OUT / "dev-index.json")
    blind(OUT, [h["id"] for h in new])
    distances = {r["id"]: distance(r, refs) for r in new}
    save(FRESH / "distance.json", distances)
    save(FRESH / "index.json", new)
    return new, refs


def plan():
    if LOCK.exists():
        raise FileExistsError(LOCK)
    new, refs = source()
    actions = read(budget.ACTIONS)
    programs = list(budget.plans(refs + new, actions))
    keys = [r["id"] for r in new]
    keep = [r for r in programs if r["id"] in keys]
    save(FRESH / "programs.json", keep)
    shutil.copytree(OUT / "models", FRESH / "models", dirs_exist_ok=True)
    policy = learn.run_test(FRESH / "index.json", budget.ACTIONS, FRESH, learn.CONFIG_PATH)
    orders = report.organize(keys, keep + policy)
    for order in orders.values():
        budget.choose(dict.fromkeys((a["id"] for a in actions), 0), order, report.MAIN)
    files = [*FRESH.glob("*.json"), *FRESH.glob("models/*.pt"), budget.ACTIONS]
    save(LOCK, {str(f): hashlib.sha256(f.read_bytes()).hexdigest() for f in files})
    print("Заморожено", len(orders), "порядков")


def score():
    verify(Path(), read(LOCK))
    distances = read(FRESH / "distance.json")
    keys = [r["id"] for r in read(FRESH / "index.json")]
    unseen = [k for k in keys if distances[k] > cohort.split._NEAR + 1e-12]
    orders = report.organize(keys, read(FRESH / "programs.json") + read(FRESH / "policy.json"))
    actions = read(budget.ACTIONS)
    gains = {key: budget.measured(key, actions) for key in keys}
    for group, chosen in [("all", keys), ("far", unseen)]:
        print(group, len(chosen))
        if chosen:
            save(FRESH / f"{group}-results.json", report.study(chosen, orders, gains))


if __name__ == "__main__":
    {"plan": plan, "score": score}[sys.argv[1]]()
