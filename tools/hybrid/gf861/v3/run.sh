#!/bin/bash
set -euo pipefail
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 GF37_FINAL=1
root=outputs/gf861-v3
code=tools/hybrid/gf861/v3
python3 -m tools.hybrid.gf861.v3.seal
date -u
node "$code/exam.mjs" 0 2 > "$root/logs/even" 2>&1 &
first=$!
node "$code/exam.mjs" 1 2 > "$root/logs/odd" 2>&1 &
second=$!
wait "$first"
wait "$second"
date -u
node tools/hybrid/gf861/v2/analysis/changes.mjs "$root" > "$root/changes.json"
python3 -m tools.hybrid.gf861.v3.analysis.summary
date -u
node "$code/gallery/build.mjs" "$root"
date -u
