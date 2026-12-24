#!/bin/bash
set -euo pipefail
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 GF37_FINAL=1
root=outputs/gf861-v3
for wait_step in $(seq 1 200); do
  if [ "$(find "$root/train" -name '*.json' | wc -l)" = 48 ]; then break; fi
  sleep 5
done
python3 - <<'PY'
import json
from pathlib import Path
root = Path("outputs/gf861-v3")
files = sorted((root / "train").glob("*.json"))
ids = {h["id"] for h in json.loads((root / "mini.json").read_bytes())["houses"]}
assert {p.stem for p in files} == ids and len(ids) == 48
rows = [r for f in files for r in json.loads(f.read_bytes())["rows"]]
assert len(rows) == 1152 and sum(x["parent"] is not None for x in rows) == 768
print("training", len(rows), sum(x["ok"] for x in rows), sum(x["full"] for x in rows))
PY
sha256sum "$root"/train/*.json > "$root/train.sha256"
python3 -u -m tools.hybrid.gf861.v3.values > "$root/logs/fit-values" 2>&1 &
weights=$!
python3 -u -m tools.hybrid.gf861.v3.policy --epochs 20 --batch-size 64 --checkpoint-every 2 > "$root/logs/fit-policy" 2>&1
wait "$weights"
date -u
