#!/usr/bin/env bash
# Requires the original GF9.1 panels, projects, train and sweep measurements.
set -euo pipefail
cd "$(dirname "$0")/../../.."
export GF37_FINAL=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
src=tools/hybrid/gf10
out=outputs/gf10
mkdir -p "$out"

measure_panel() {
  local split=$1
  sha256sum --quiet -c "$out/generation.sha256"
  bash "$src/workers.sh" scan "$split"
  if [[ ! -f "$out/$split-shutters.json" ]]; then
    node "$src/shutters.mjs" "$split"
  fi
}

if [[ ! -f "$out/generation.sha256" ]]; then
  node "$src/scan.mjs" select
  sha256sum "$src"/{layout,scan,judge}.mjs tools/hybrid/gf9/engine.mjs "$out/panel.json" >"$out/generation.sha256"
fi
if [[ ! -f "$out/frozen.sha256" ]]; then
  measure_panel train
  python3 -m tools.hybrid.gf10.report train
  python3 -m tools.hybrid.gf10.choice fit
  frozen=("$src"/{shutters.mjs,report.py,choice.py} docs/hybrid/gf10/protocol.md
    "$out"/{gate.json,train-shutters.json} "$out"/train/*.json)
  if [[ -f "$out/model.pt" ]]; then frozen+=("$out/model.pt"); fi
  sha256sum "${frozen[@]}" >"$out/frozen.sha256.new"
  mv "$out/frozen.sha256.new" "$out/frozen.sha256"
fi
sha256sum --quiet -c "$out/generation.sha256" "$out/frozen.sha256"
if [[ ! -f "$out/measured.sha256" ]]; then
  for split in main repeat; do measure_panel "$split"; done
  sha256sum "$out"/{main,repeat}/*.json "$out"/{main,repeat}-shutters.json >"$out/measured.sha256.new"
  mv "$out/measured.sha256.new" "$out/measured.sha256"
fi
sha256sum --quiet -c "$out"/{generation,frozen,measured}.sha256
python3 -m tools.hybrid.gf10.report
python3 -m tools.hybrid.gf10.causes
python3 -m tools.hybrid.gf10.choice evaluate
bash "$src/workers.sh" render test
node "$src/render.mjs" finish
python3 -m tools.hybrid.gf10.portable
sha256sum --quiet -c "$out"/{generation,frozen,measured}.sha256
