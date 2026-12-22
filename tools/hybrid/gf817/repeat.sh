#!/usr/bin/env bash
# Requires the saved GF8.16 inputs, weights and all prior synthetic series.
set -euo pipefail
cd "$(dirname "$0")/../../.."
d=outputs/gf817
p=tools/hybrid/gf817
if [[ -e "$d" ]]; then
 echo "Для повтора используйте отдельное дерево без $d" >&2
 exit 1
fi
export PATH=/root/dev/gen-facade/.venv/bin:$PATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1;
sha256sum --quiet -c outputs/gf816/{model,policy,test}.sha256
run_batch() {
 local name=$1
 shift
 local -a pids=()
 for i in 0 1 2; do
   node "$@" "$i" 3 >"outputs/gf817/$name-$i.log" 2>&1 &
   pids+=("$!")
 done
 local rc=0
 for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
 return "$rc"
}

set -eu
export GF37_FINAL=1
src=tools/hybrid/fresh/arch37
studio=/root/dev/gen-facade-30/tmp/gf31/site
dir=outputs/gf817/series
mkdir -p "$dir/pool" "$dir/source"
sh "$src/parallel.sh" "$src/pool.mjs" "$studio" "$dir/pool" 551000 3 >$dir/pool.log 2>&1
sh "$src/parallel.sh" "$src/source.mjs" "$studio" "$dir/pool" "$dir/source" >$dir/source.log 2>&1
tail -2 "$dir/source.log"
sha256sum tools/hybrid/gf817/{control.mjs,experiment.py,scan.mjs,rows.mjs} docs/hybrid/gf817/protocol.md outputs/gf816/{rankers.pt,fit.json,sight.pt,sight-fit.json} >outputs/gf817/policy.sha256
run_batch prior "$p/control.mjs"
run_batch diagnosis "$p/scan.mjs" diagnosis
node "$p/audit.mjs" diagnosis
sha256sum outputs/gf817/prior/*.json > outputs/gf817/prior.sha256
run_batch test tools/hybrid/gf817/scan.mjs test
sha256sum outputs/gf817/test/*.json > outputs/gf817/test.sha256
python3 -m tools.hybrid.gf817.experiment | tee outputs/gf817/summary.log
run_batch verify tools/hybrid/gf817/audit.mjs test
python3 -m tools.hybrid.gf817.visual | tee outputs/gf817/visual.log
python3 -m tools.hybrid.gf817.split
node "$p/trim.mjs"
python3 -m tools.hybrid.gf817.trim
node "$p/followup.mjs"
python3 -m tools.hybrid.gf817.visual --screened
mkdir -p "$d/confirm"
sha256sum docs/hybrid/gf817/confirmation.md "$p"/trim.{mjs,py} >"$d/confirm/plan.sha256"
sha256sum docs/hybrid/gf817/substitution.md "$p"/confirm.{py,mjs} >"$d/confirm/method.sha256"
set -eu
export GF37_FINAL=1
src=tools/hybrid/fresh/arch37
studio=/root/dev/gen-facade-30/tmp/gf31/site
dir=outputs/gf817/confirm/series
mkdir -p "$dir/pool" "$dir/source"
sh "$src/parallel.sh" "$src/pool.mjs" "$studio" "$dir/pool" 561000 4 >$dir/pool.log 2>&1
sh "$src/parallel.sh" "$src/source.mjs" "$studio" "$dir/pool" "$dir/source" >$dir/source.log 2>&1
tail -2 "$dir/source.log"
run_batch confirm tools/hybrid/gf817/confirm.mjs
sha256sum outputs/gf817/confirm/rows/*.json >outputs/gf817/confirm/rows.sha256
python3 -m tools.hybrid.gf817.confirm | tee outputs/gf817/confirm/stats.log
run_batch review tools/hybrid/gf817/verifyConfirm.mjs
node "$p/gallery.mjs"
/usr/bin/python3 tests/gf817_browser.py
sha256sum --quiet -c "$d"/{prior,policy,test}.sha256 "$d"/confirm/{rows,method,plan}.sha256
python3 -m zipfile -c "$d/gf817.zip" "$d/index.html" "$d/confirm.html"
