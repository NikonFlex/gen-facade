#!/bin/bash
set -euo pipefail
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 GF37_FINAL=1
R=outputs/gf862
P=tools.hybrid.gf862.core
sha256sum -c "$R/train.sha256"
sha256sum -c "$R/study.sha256"
for m in multi single ar box; do
  python3 -c "import json; assert len(json.load(open('$R/models/$m.json'))['logs'])==24"
done
test ! -e "$R/raw"
sha256sum "$R"/models/*.{pt,json} >"$R/base-weights.sha256"
python3 -u -m "$P.study" adapt
sha256sum "$R"/models/rest.{pt,json} >"$R/rest.sha256"
for arm in multi box single ar before rest; do
  python3 -u -m "$P.study" "$arm"
done
python3 -u -m "$P.repair"
python3 -u -m "$P.totals"
