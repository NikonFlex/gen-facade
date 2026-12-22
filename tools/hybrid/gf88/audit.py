"""Compare the neural decisions and the actual engine calls. Pack local replay data."""

import json
import zipfile

from tools.hybrid.gf88 import policy


def verify(row, d, live):
    key = (d["house"], d["target"])
    if (
        (live["house"], live["target"]) != key
        or row["id"] != d["house"]
        or live["base"] != row["base"]
    ):
        raise ValueError(f"Different initial state {key}")
    run = d["runs"]["neural"]
    if any(live[k] != v for k, v in run.items()):
        raise ValueError(f"Decision mismatch {key}")
    if len(set(run["steps"])) != policy.BUDGET or list(map(int, live["answers"])) != run["steps"]:
        raise ValueError(f"Invalid order {key}")
    bank = {a["code"]: a["result"] for a in row["actions"]}
    for code, answer in live["answers"].items():
        if bank[int(code)] != answer:
            raise ValueError(f"Different feedback {key} {code}")


def main():
    root = policy.ROOT
    rows = policy.load([(461, 36), (481, 36)])
    decisions = json.loads((root / "decisions.json").read_text())
    actual = [
        json.loads(line)
        for s in (461, 481)
        for line in (root / f"live{s}.jsonl").read_text().splitlines()
    ]
    expected = [(d, t) for d in rows for t in policy.TARGETS]
    unique = set()
    for (row, target), decision, live in zip(expected, decisions, actual, strict=True):
        if target != decision["target"]:
            raise ValueError("Wrong target order")
        verify(row, decision, live)
        unique.update((row["id"], k) for k in live["steps"])
    switch = [json.loads(line) for line in (root / "switch.jsonl").read_text().splitlines()]
    extra = json.loads((root / "supplement.json").read_text())
    checks = {
        (d["house"], d["target"]): d["runs"]["switch"]
        for group in extra.values()
        for d in group["decisions"]
    }
    if len({(r["house"], r["target"]) for r in switch}) != 15:
        raise ValueError("Incomplete live switch smoke")
    for record in switch:
        hid = record["house"]
        path = root / "rows" / (hid + ".json")
        if not path.exists():
            path = root / "extra" / (hid + ".json")
        run = checks[hid, record["target"]]
        verify(
            json.loads(path.read_text()),
            dict(house=hid, target=record["target"], runs={"neural": run}),
            record,
        )
    summary = dict(
        switch_verified=len(switch) * policy.BUDGET,
        houses=len(rows),
        jobs=len(actual),
        verified=len(actual) * policy.BUDGET,
        unique=len(unique),
    )
    (root / "audit.json").write_text(json.dumps(summary) + "\n")
    print(summary)
    files = [
        "controller.pt",
        "training.json",
        "decisions.json",
        "results.json",
        "live461.jsonl",
        "live481.jsonl",
        "audit.json",
        "index.html",
        "supplement.json",
        "switch.jsonl",
    ]
    with zipfile.ZipFile(root / "experiment.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for path in (
            [root / x for x in files]
            + sorted((root / "rows").glob("*.json"))
            + sorted((root / "extra").glob("*.json"))
        ):
            z.write(path, path.relative_to(root))
    with zipfile.ZipFile(root / "experiment.zip") as z:
        if z.testzip() is not None or len(z.namelist()) != len(files) + 239:
            raise ValueError("Archive contents")


if __name__ == "__main__":
    main()
