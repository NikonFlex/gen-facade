#!/usr/bin/env bash
# Requires the local simulator 3.7 and the GF8.19 and GF8.20 series.
set -euo pipefail
cd "$(dirname "$0")/../../.."
if [[ -e outputs/gf821 ]]; then
 echo "Для повтора используйте отдельное дерево без outputs/gf821" >&2
 exit 1
fi
unset GF820_DIR
export PATH=/root/dev/gen-facade/.venv/bin:$PATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export GF37_FINAL=1
src=tools/hybrid/fresh/arch37
studio=/root/dev/gen-facade-30/tmp/gf31/site
dir=outputs/gf821/series
mkdir -p "$dir/pool" "$dir/source"
sh "$src/parallel.sh" "$src/pool.mjs" "$studio" "$dir/pool" 601000 2 >$dir/pool.log 2>&1
sh "$src/parallel.sh" "$src/source.mjs" "$studio" "$dir/pool" "$dir/source" >$dir/source.log 2>&1
tail -2 "$dir/source.log"
d=outputs/gf821
p=tools/hybrid/gf821
sha256sum docs/hybrid/gf821/protocol.md "$p"/{install.mjs,frames.mjs,run.mjs,vision.py} tools/hybrid/gf820/{scan,light}.mjs >"$d/inputs.sha256"
run_batch() {
 local name=$1
 shift
 local -a pids=()
 for i in 0 1 2; do
   node "$@" "$i" 3 >"outputs/gf821/$name-$i.log" 2>&1 &
   pids+=("$!")
 done
 local rc=0
 for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
 return "$rc"
}

run_batch train "$p/frames.mjs" train
run_batch dev "$p/frames.mjs" dev
python3 -u -m tools.hybrid.gf821.vision train >"$d/learn.log" 2>&1 &
learn=$!
run_batch test "$p/run.mjs"
wait "$learn"
sha256sum --quiet -c "$d"/{inputs,vision}.sha256
sha256sum "$d"/test/*.json >"$d/test.sha256"
python3 -m tools.hybrid.gf821.vision test
python3 -m tools.hybrid.gf821.report
sha256sum docs/hybrid/gf821/change.md "$p"/{reserve.mjs,change.py} >"$d/change.sha256"
run_batch extra "$p/reserve.mjs"
python3 -m tools.hybrid.gf821.change
node "$p/gallery.mjs"
/usr/bin/python3 tests/gf821_browser.py
sha256sum --quiet -c "$d"/{inputs,vision,test,change}.sha256
