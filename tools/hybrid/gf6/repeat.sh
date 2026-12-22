#!/bin/sh
# Use a clean worktree with Studio 3.7 and the series441 houses (see results.md).
set -eu
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export TOKENIZERS_PARALLELISM=false HF_HUB_OFFLINE=1
test -f outputs/series441/index.json
mkdir outputs/gf6
sh tools/hybrid/gf6/houses.sh
python -m tools.hybrid.gf6.pilot
sha256sum tools/hybrid/gf6/engine.mjs tools/hybrid/gf6/primitives.mjs \
  tools/hybrid/gf6/controls.py outputs/gf6/index.json >outputs/gf6/train.sha256
printf '%s\n' 0 1 2 | xargs -P 3 -I{} python -m tools.hybrid.gf6.controls {}/3
sha256sum -c outputs/gf6/train.sha256
python -m tools.hybrid.gf6.controls
python -m tools.hybrid.gf6.experiment plan
python -u -m tools.hybrid.gf6.experiment all
python -m tools.hybrid.gf6.report
python -m tools.hybrid.gf6.audit --repeat-engine
node tools/hybrid/gf6/gallery/build.mjs
