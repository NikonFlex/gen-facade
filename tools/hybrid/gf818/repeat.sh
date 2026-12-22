#!/usr/bin/env bash
# Requires the saved GF8.17 panels, GF8.16 rankers, 3.7 studio and prior series.
set -euo pipefail
cd "$(dirname "$0")/../../.."
d=outputs/gf818
p=tools/hybrid/gf818
if [[ -e "$d" ]]; then
 echo "Для повтора используйте отдельное дерево без $d" >&2
 exit 1
fi
export PATH=/root/dev/gen-facade/.venv/bin:$PATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1;
sha256sum --quiet -c outputs/gf817/confirm/rows.sha256
mkdir -p "$d"
sha256sum "$p"/*.{mjs,py,html} docs/hybrid/gf818/{protocol,vision,paired}.md \
 outputs/gf817/{trim.json,confirm/report.json} outputs/gf817/test/*.json > "$d/inputs.sha256"
run_batch() {
 local name=$1
 shift
 local -a pids=()
 for i in 0 1 2; do
   node "$@" "$i" 3 >"outputs/gf818/$name-$i.log" 2>&1 &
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
dir=outputs/gf818/series
mkdir -p "$dir/pool" "$dir/source"
sh "$src/parallel.sh" "$src/pool.mjs" "$studio" "$dir/pool" 571000 5 >$dir/pool.log 2>&1
sh "$src/parallel.sh" "$src/source.mjs" "$studio" "$dir/pool" "$dir/source" >$dir/source.log 2>&1
tail -2 "$dir/source.log"
run_batch scan "$p/scan.mjs"
sha256sum "$d"/rows/*.json >"$d/rows.sha256"
python3 -m tools.hybrid.gf818.policy
sha256sum "$d"/{quality.pt,fit.json} outputs/gf816/rankers.pt > "$d/model.sha256"
python3 -m tools.hybrid.gf818.report
python3 -m tools.hybrid.gf818.report --test
run_batch audit "$p/audit.mjs"
node "$p/style.mjs"
node "$p/review.mjs"
node "$p/views.mjs"
python3 -m tools.hybrid.gf818.vision
node "$p/paired.mjs"
python3 -m tools.hybrid.gf818.paired
node "$p/gallery.mjs"
/usr/bin/python3 tests/gf818_browser.py
sha256sum --quiet -c "$d"/{inputs,model,rows}.sha256 outputs/gf817/confirm/rows.sha256
