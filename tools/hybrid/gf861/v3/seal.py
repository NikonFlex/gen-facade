"""Preserve experiment inputs before using the frozen exam graphs."""

import hashlib
import json
from pathlib import Path

from tools.hybrid.gf861.v3 import intent_data

CODE = Path("tools/hybrid/gf861")
ROOT = Path("outputs/gf861-v3")
DOCS = Path("docs/hybrid/gf861/v3")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def freeze(path, obj):
    data = json.dumps(obj, ensure_ascii=False, indent=2).encode()
    if path.exists() and path.read_bytes() != data:
        raise ValueError(f"Frozen input changed: {path}")
    if not path.exists():
        path.write_bytes(data)


def text_inputs():
    held = [b["text"] for b in read(ROOT / "panel.json")["briefs"]]
    held.extend(b["text"] for b in read(ROOT / "intent/eval_ru40.json")["items"])
    held.extend(b["text"] for b in read(ROOT / "intent/blind.json")["items"])
    normalized = {intent_data.normalize_text(s) for s in held}
    for name, rows in zip(("train", "val"), intent_data.build_splits(), strict=True):
        if normalized.intersection(intent_data.normalize_text(r.text) for r in rows):
            raise ValueError("Text collision")
        freeze(ROOT / f"intent/{name}.json", [vars(r) for r in rows])


def inputs():
    yield from [
        DOCS / "protocol.md",
        DOCS / "ru40.txt",
        CODE / "analysis/report.py",
        CODE / "v2/analysis/changes.mjs",
        CODE / "v3/analysis/summary.py",
        DOCS / "compute.md",
        CODE / "search.mjs",
        CODE / "judge.mjs",
        Path("outputs/gf861-v2/graphs.json"),
        Path("outputs/gf861-v2/panel.json"),
    ]
    for folder, pattern in (("engine", "*.mjs"), ("v3", "*.mjs"), ("v3", "*.py")):
        yield from sorted((CODE / folder).glob(pattern))
    yield from [CODE / "v2/dsl.mjs", CODE / "v2/graph.mjs", CODE / "v3/train.sh"]
    for folder, pattern in (("train", "*.json"), ("models", "*.pt"), ("intent", "*.json")):
        yield from sorted((ROOT / folder).glob(pattern))
    for name in ("panel", "training", "contours", "mini"):
        yield ROOT / f"{name}.json"


def main():
    if len(list((ROOT / "models").glob("*.pt"))) != 4:
        raise ValueError("Incomplete model set")
    if read(ROOT / "models/policy.stats.json")["epochs_done"] != 20:
        raise ValueError("Incomplete training")
    if (ROOT / "panel.json").read_bytes() != Path("outputs/gf861-v2/panel.json").read_bytes():
        raise ValueError("Changed test inputs")
    text_inputs()
    freeze(ROOT / "freeze.json", {str(f): digest(f) for f in inputs()})
    print(digest(ROOT / "freeze.json"))


if __name__ == "__main__":
    main()
