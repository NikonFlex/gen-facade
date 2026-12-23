#!/usr/bin/env bash
# Run in the project environment, with GF9.1 and the GF10 panel available.
set -euo pipefail
cd "$(dirname "$0")/../../.."
export GF37_FINAL=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
src=tools/hybrid/gf11
out=outputs/gf11
mkdir -p "$out"
if [[ ! -f "$out/frozen.sha256" ]]; then
  node "$src/scan.mjs" select
  sha256sum docs/hybrid/gf11/protocol.md "$src"/{measure,menu,scan}.mjs tools/hybrid/gf10/layout.mjs "$out/panel.json" >"$out/frozen.sha256"
fi
sha256sum --quiet -c "$out/frozen.sha256"
if [[ ! -f "$out/level.sha256" ]]; then
  node "$src/level.mjs" select
  sha256sum docs/hybrid/gf11/level.md "$src/level.mjs" "$out/reserve.json" >"$out/level.sha256"
fi
sha256sum --quiet -c "$out/level.sha256"
if [[ ! -f "$out/measured.sha256" ]]; then
  for split in main repeat; do
    bash "$src/workers.sh" scan "$split"
    bash "$src/workers.sh" level "level_$split"
  done
  sha256sum "$out"/{main,repeat,level_main,level_repeat}/*.json >"$out/measured.sha256.new"
  mv "$out/measured.sha256.new" "$out/measured.sha256"
fi
sha256sum --quiet -c "$out"/{frozen,level,measured}.sha256
python3 -m tools.hybrid.gf11.report
python3 -m tools.hybrid.gf11.diagnostic
if [[ ! -f "$out/supplement.sha256" ]]; then
  bash "$src/workers.sh" control test
  bash "$src/workers.sh" visibility test
  sha256sum "$src"/{visibility,control}.mjs "$out"/{control,visibility}/*.json >"$out/supplement.sha256.new"
  mv "$out/supplement.sha256.new" "$out/supplement.sha256"
fi
sha256sum --quiet -c "$out/supplement.sha256"
python3 -m tools.hybrid.gf11.comparison
python3 -m tools.hybrid.gf11.visibility
python3 -m tools.hybrid.gf11.select
bash "$src/workers.sh" render test
node "$src/render.mjs" finish
python3 -m tools.hybrid.gf11.portable
sha256sum --quiet -c "$out"/{frozen,level,measured,supplement}.sha256
