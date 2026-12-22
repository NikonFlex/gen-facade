#!/usr/bin/env bash
# Requires the local simulator 3.7 and the GF8.19 source series.
set -euo pipefail
cd "$(dirname "$0")/../../.."
if [[ -e outputs/gf820 ]]; then
 echo "Для повтора используйте отдельное дерево без outputs/gf820" >&2
 exit 1
fi
unset GF820_DIR
export PATH=/root/dev/gen-facade/.venv/bin:$PATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1;
set -eu
export GF37_FINAL=1
src=tools/hybrid/fresh/arch37
studio=/root/dev/gen-facade-30/tmp/gf31/site
dir=outputs/gf820/series
mkdir -p "$dir/pool" "$dir/source"
sh "$src/parallel.sh" "$src/pool.mjs" "$studio" "$dir/pool" 591000 1 >$dir/pool.log 2>&1
sh "$src/parallel.sh" "$src/source.mjs" "$studio" "$dir/pool" "$dir/source" >$dir/source.log 2>&1
tail -2 "$dir/source.log"
d=outputs/gf820
p=tools/hybrid/gf820
sha256sum docs/hybrid/gf820/protocol.md "$p"/{scan.mjs,light.mjs,compare.py} tools/hybrid/gf819/learn.py >"$d/inputs.sha256"
run_batch() {
 local name=$1
 shift
 local -a pids=()
 for i in 0 1 2; do
   node "$@" "$i" 3 >"outputs/gf820/$name-$i.log" 2>&1 &
   pids+=("$!")
 done
 local rc=0
 for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
 return "$rc"
}

run_batch train "$p/scan.mjs" train
sha256sum "$d"/train/*.json >"$d/train.sha256"
python3 -m tools.hybrid.gf820.compare train
sha256sum "$d"/{decor.pt,fit.json} >"$d/model.sha256"
run_batch test "$p/scan.mjs" test
sha256sum "$d"/test/*.json >"$d/test.sha256"
sha256sum --quiet -c "$d"/{inputs,train,model,test}.sha256
python3 -m tools.hybrid.gf820.compare test
run_batch audit "$p/audit.mjs"
node "$p/seam.mjs"
python3 -m tools.hybrid.gf820.visual
node "$p/gallery.mjs"
/usr/bin/python3 tests/gf820_browser.py
sha256sum --quiet -c "$d"/{inputs,train,model,test}.sha256
