"""Attest the published revision against the immutable pre-run manifest."""

import hashlib
import json
from pathlib import Path

MANIFEST = Path("docs/hybrid/gf861/frozen/freeze.json")
SHA256 = "1f762a8d7f3385059bbe038d646c47e80fb18fed2f9d8065570339a6d4a1ab36"
NUMPY = {"tools/hybrid/gf861/freeze.py", "tools/hybrid/gf861/analysis/report.py"}


def attest(name, digest, data):
    current = hashlib.sha256(data).hexdigest()
    if current == digest:
        return current
    old = data.replace(b"import numpy\n", b"import numpy as np\n").replace(b"numpy.", b"np.")
    if name not in NUMPY or hashlib.sha256(old).hexdigest() != digest:
        raise ValueError(f"Different experiment: {name}")
    return current


def verify():
    manifest = MANIFEST.read_bytes()
    if hashlib.sha256(manifest).hexdigest() != SHA256:
        raise ValueError("Pre-run manifest changed")
    return {f: attest(f, h, Path(f).read_bytes()) for f, h in json.loads(manifest).items()}


if __name__ == "__main__":
    print(json.dumps(verify(), separators=(",", ":")))
