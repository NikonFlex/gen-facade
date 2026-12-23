#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
export PATH=/root/dev/gen-facade/.venv/bin:$PATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
p=tools/hybrid/gf829
d=outputs/gf829
shards(){
 local task=$1 step=$2 rc=0
 local -a pids=()
 for i in 0 1 2; do
  node "$p/$task.mjs" "$step" "$i" 3 >"$d/$step-$i.log" 2>&1 &
  pids+=("$!")
 done
 for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
 test "$rc" = 0
}
if [[ -e "$d" ]]; then
 echo "Для повтора используйте отдельное дерево без outputs/gf829" >&2
 exit 1
fi
dir="$d/series"
src=tools/hybrid/fresh/arch37
studio=/root/dev/gen-facade-30/tmp/gf31/site
mkdir -p "$dir"/{source,pool}
(
 export GF37_FINAL=1
 sh "$src/parallel.sh" "$src/pool.mjs" "$studio" "$dir/pool" 641000 0 >"$dir/pool.log" 2>&1
 sh "$src/parallel.sh" "$src/source.mjs" "$studio" "$dir/pool" "$dir/source" >"$dir/source.log" 2>&1
)
node "$p/data.mjs" split
sha256sum --quiet -c outputs/gf826/{train,inputs}.sha256 outputs/gf827/{inputs,test}.sha256 outputs/gf828/inputs.sha256
sha256sum docs/hybrid/gf829/protocol.md "$p"/{data.mjs,features.mjs,learn.py} tools/hybrid/gf825/learn.py tools/hybrid/gf82{5,6,7,8}/run.mjs "$d"/series/source/houses/*/{project,plan}.json > "$d/inputs.sha256"
shards data train
test "$(wc -l < <(cat "$d"/train-*.log))" = 287
sha256sum --quiet -c "$d/inputs.sha256"
sha256sum "$d"/train/*.json > "$d/train.sha256"
python3 -m tools.hybrid.gf829.learn train --root "$d"
sha256sum "$d"/{fit.json,weights.pt} > "$d/fit.sha256"
sha256sum --quiet -c "$d"/{inputs,train,fit}.sha256
sha256sum "$p"/{run,metrics}.mjs > "$d/selection.sha256"
shards data menu
python3 -m tools.hybrid.gf829.learn predict --root "$d"
node "$p/run.mjs" order
test ! -e "$d/test"
sha256sum "$d"/menu/*.json "$d"/{order,scores}.json > "$d/order.sha256"
sha256sum --quiet -c "$d"/{inputs,train,fit,selection,order}.sha256
shards run test
test "$(cat "$d"/test-*.log | wc -l)" = 48
sha256sum "$d"/test/*.json > "$d/test.sha256"
sha256sum --quiet -c "$d"/{inputs,train,fit,selection,order,test}.sha256
shards audit audit
test "$(grep -h '"ok":true' "$d"/audit-*.log | wc -l)" = 48
node "$p/report.mjs"
node "$p/gallery.mjs"
test -s "$d/index.html"
/usr/bin/python3 tests/gf829_browser.py
sha256sum --quiet -c "$d"/{inputs,train,fit,selection,order,test}.sha256
