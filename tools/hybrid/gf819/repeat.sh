#!/usr/bin/env bash
# Requires the local simulator 3.7, synthetic series through GF8.18 and system Playwright.
set -euo pipefail
cd "$(dirname "$0")/../../.."
d=outputs/gf819
p=tools/hybrid/gf819
if [[ -e "$d" ]]; then
 echo "Для повтора используйте отдельное дерево без $d" >&2
 exit 1
fi
export PATH=/root/dev/gen-facade/.venv/bin:$PATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1;
mkdir -p "$d"
sha256sum "$p"/*.{mjs,html,py} docs/hybrid/gf819/{protocol,belt}.md >"$d/inputs.sha256"
run_batch() {
 local name=$1
 shift
 local -a pids=()
 for i in 0 1 2; do
   node "$@" "$i" 3 >"outputs/gf819/$name-$i.log" 2>&1 &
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
dir=outputs/gf819/series
mkdir -p "$dir/pool" "$dir/source"
sh "$src/parallel.sh" "$src/pool.mjs" "$studio" "$dir/pool" 581000 0 >$dir/pool.log 2>&1
sh "$src/parallel.sh" "$src/source.mjs" "$studio" "$dir/pool" "$dir/source" >$dir/source.log 2>&1
tail -2 "$dir/source.log"
sha256sum docs/hybrid/gf819/protocol.md "$p"/{surface,scan}.mjs >"$d/scan.sha256"
run_batch train "$p/scan.mjs" train
sha256sum "$d"/train/*.json "$p"/{compare,learn}.py > "$d/training.sha256"
python3 -m tools.hybrid.gf819.compare train
sha256sum "$d"/{finish.pt,fit.json} > "$d/model.sha256"
run_batch diag "$p/scan.mjs" diag
python3 -m tools.hybrid.gf819.compare diag
run_batch test "$p/scan.mjs" test
sha256sum --quiet -c "$d"/{scan,training,model}.sha256
sha256sum "$d"/{diag,test}/*.json > "$d/rows.sha256"
python3 -m tools.hybrid.gf819.compare test
run_batch audit tools/hybrid/gf819/audit.mjs
node tools/hybrid/gf819/audit.mjs join
python3 -m tools.hybrid.gf819.pixels >"$d/pixels.json"
node "$p/belt.mjs" diag
node "$p/belt.mjs" test
node "$p/brick.mjs"
node "$p/review.mjs"
node "$p/gallery.mjs" --review
/usr/bin/python3 tests/gf819_browser.py --review
sha256sum --quiet -c "$d"/{inputs,scan,rows,training,model}.sha256
