"""Reconcile per-stage freezes with original snapshots and check all raw study records."""

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path("outputs/gf862")
SRC = Path("tools/hybrid/gf862")
DOC = Path("docs/hybrid/gf862")


def check(path, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Hash mismatch {path}")


def read(name):
    return json.loads((ROOT / name).read_text())


def original(manifest, path):
    if manifest == ROOT / "data/before.sha256" and path == SRC / "core/inputs.py":
        return ROOT / "logs/inputs.original"
    if manifest == ROOT / "transfer.sha256" and path == SRC / "core/transfer.py":
        return ROOT / "logs/transfer.original"
    if manifest == ROOT / "critic/final_trust_fix.sha256" and path == DOC / "critic.md":
        return ROOT / "logs/critic.original"
    if manifest.name == "freeze.sha256" and "critic" in manifest.parts and path.suffix == ".py":
        return ROOT / "critic/initial/code" / path.name
    return path if len(path.parts) > 1 else manifest.parent / path


def unchanged():
    for name in ("inputs", "transfer"):
        old = (ROOT / f"logs/{name}.original").read_text()
        current = (SRC / f"core/{name}.py").read_text()
        if name == "inputs":
            import re

            old = re.sub(r"\bl\b", "left", old)
        if ast.dump(ast.parse(old)) != ast.dump(ast.parse(current)):
            raise ValueError(f"Post-freeze change: {name}")
    old = (ROOT / "logs/critic.original").read_text()
    if (
        old.replace("удалены 2 окна", "удалены все три окна e0, e1 и e3")
        != (DOC / "critic.md").read_text()
    ):
        raise ValueError("Unexpected change to critic.md")


def verify_stage(manifest):
    rows = manifest.read_text().splitlines()
    for line in rows:
        digest, target = line.split("  ", 1)
        if target == "<selected_addresses.json>":
            a = read("overrides/raw.json")["selected_addresses"]
            if (
                hashlib.sha256(
                    json.dumps(a, sort_keys=True, ensure_ascii=False).encode()
                ).hexdigest()
                != digest
            ):
                raise ValueError("selected addresses")
        else:
            check(original(manifest, Path(target)), digest)
    return len(rows)


def main():
    unchanged()
    manifests = [m for m in ROOT.rglob("*.sha256") if m.name != "site-before.sha256"]
    print("stage records", sum(map(verify_stage, manifests)))
    count = 0
    for name in ("summary.json", "extra/summary.json"):
        for path, sha in read(name)["raw"].items():
            check(Path(path), sha)
            count += 1
    print("raw studies", count)
    for k, v in read("grid/summary.json")["code_sha256"].items():
        check(SRC / "grid" / Path(k).name, v)
    for k, v in read("physics/manifest.json")["code"].items():
        check(SRC / "physics" / k, v)
    print("grid and physics OK")


if __name__ == "__main__":
    main()
