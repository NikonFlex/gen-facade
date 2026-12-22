#!/bin/sh
# Run only in a clean worktree with the 3.7 archives available (see results.md).
set -eu
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
mkdir -p outputs
if [ -e outputs/index.json ] || [ -e outputs/rows ]; then
 echo "Нужен чистый каталог outputs без предыдущего опыта" >&2
 exit 1
fi
measure_grid() {
 printf '%s\n' 0 1 2 | xargs -P 3 -I{} node tools/hybrid/gf5/measure.mjs "$1" outputs/rows {}/3
}
python -m tools.hybrid.gf5.cohort
python - <<'PY'
import json
from pathlib import Path
index = json.loads(Path("outputs/index.json").read_text())
for part in ("dev", "test"):
    rows = [r for r in index if (r["split"] == "test") == (part == "test")]
    Path(f"outputs/{part}-index.json").write_text(json.dumps(rows, indent=2))
PY
measure_grid outputs/dev-index.json
python -m tools.hybrid.gf5.budget
python -m tools.hybrid.gf5.learn dev
python -m tools.hybrid.gf5.report dev
python -m tools.hybrid.gf5.learn test
sha256sum outputs/models/*.pt outputs/*policy.json outputs/selection.json outputs/programs.json \
  outputs/*index.json outputs/cohort.json tools/hybrid/gf5/*.* >outputs/frozen.sha256
measure_grid outputs/test-index.json
sha256sum -c outputs/frozen.sha256
python -m tools.hybrid.gf5.report test
node tools/hybrid/gf5/gallery/build.mjs
sh tools/hybrid/gf5/new_houses.sh 441
python -m tools.hybrid.gf5.confirm plan
measure_grid outputs/series441/index.json
python -m tools.hybrid.gf5.confirm score
python -m tools.hybrid.gf5.galleries 441
sh tools/hybrid/gf5/new_houses.sh 451
python -m tools.hybrid.gf5.pairs plan
measure_grid outputs/series451/index.json
python -m tools.hybrid.gf5.pairs score
python -m tools.hybrid.gf5.galleries 451
