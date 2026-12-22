#!/usr/bin/env bash
# Requires the earlier synthetic house series and the fixed GF8.15 weights.
set -euo pipefail
cd "$(dirname "$0")/../../.."
export PATH=/root/dev/gen-facade/.venv/bin:$PATH
export GF37_FINAL=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
d=outputs/gf816
p=tools/hybrid/gf816
if [[ -e "$d" ]]; then
 echo "Запустите повтор в отдельном дереве с пустым путём $d" >&2
 exit 1
fi
sha256sum --quiet -c outputs/gf815/{learn,test,policy}.sha256
src=tools/hybrid/fresh/arch37
studio=/root/dev/gen-facade-30/tmp/gf31/site
dir=$d/series
mkdir -p "$dir/pool" "$dir/source"
sha256sum "$p"/*.{py,mjs,html} outputs/gf815/{rankers.pt,fit.json} docs/hybrid/gf816/protocol.md >"$d/policy.sha256"
sh "$src/parallel.sh" "$src/pool.mjs" "$studio" "$dir/pool" 541000 2
sh "$src/parallel.sh" "$src/source.mjs" "$studio" "$dir/pool" "$dir/source"
node "$p/scan.mjs" diagnosis
node "$p/limits.mjs" diagnosis
node "$p/corner.mjs"
node "$p/scan.mjs" learn
sha256sum "$d"/{train,dev}/*.json >"$d/learn.sha256"
python3 -m tools.hybrid.gf816.experiment --fit
node "$p/frames.mjs" learn
python3 -m tools.hybrid.gf816.sight --fit
sha256sum "$d"/{rankers.pt,fit.json,sight.pt,sight-fit.json} >"$d/model.sha256"
node "$p/scan.mjs" test
sha256sum "$d"/test/*.json >"$d/test.sha256"
python3 -m tools.hybrid.gf816.experiment
node "$p/limits.mjs" test
node "$p/audit.mjs"
node "$p/frames.mjs" test
python3 -m tools.hybrid.gf816.sight
python3 -m tools.hybrid.gf816.summary
python3 -m tools.hybrid.gf816.feedback
node "$p/verifyFeedback.mjs"
node "$p/gallery.mjs"
/usr/bin/python3 tests/gf816_browser.py
sha256sum --quiet -c "$d"/{policy,learn,model,test}.sha256
