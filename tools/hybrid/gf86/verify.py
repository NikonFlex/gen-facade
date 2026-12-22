"""Audit visual verdicts independently using verified GF8.5 entry zones."""

import hashlib
import json

from tools.hybrid.gf85 import agents
from tools.hybrid.gf86 import critic, review

ROOT = critic.ROOT


def verify_case(item, hid, idx):
    paths = [ROOT / "views" / f"{hid}-{i}.png" for i in [0, idx]]
    images = [hashlib.sha256(f.read_bytes()).hexdigest() for f in paths]
    if item["images"] != images or item["question"] != critic.QUESTION:
        raise ValueError(f"{hid} image mismatch")
    if item["alarm"] != critic.classify(item["scores"]):
        raise ValueError(f"{hid} visual verdict mismatch")
    rows = agents.load(f"rows/{hid}.json")["groups"][1]
    proposal, fixed = rows[idx], rows[1]
    if not (proposal["ok"] and fixed["ok"] and fixed["facts"]["belt"]):
        raise ValueError(f"{hid} invalid candidate")
    before = [proposal["facts"][k] for k in ("wood", "red")]
    after = [fixed["facts"][k] for k in ("wood", "red")]
    missing = not proposal["facts"]["belt"]
    restored = critic.repair(item["alarm"], missing, before, after)
    return dict(house=hid, option=idx, missing=missing, alarm=item["alarm"], restored=restored)


def audit():
    items = json.loads((ROOT / "critic.json").read_text())
    if set(items) != {f"{h}-{i}" for h, i in critic.cases()}:
        raise ValueError("Incomplete views")
    checks = [verify_case(items[f"{h}-{i}"], h, i) for h, i in critic.cases()]
    agents.save(ROOT / "verified.json", checks)
    for i in (0, 1, 5):
        cases = [x for x in checks if x["option"] == i]
        print(
            i,
            "alarms",
            sum(x["alarm"] for x in cases),
            "repairs",
            sum(x["restored"] for x in cases),
        )


if __name__ == "__main__":
    review.run(True)
    audit()
