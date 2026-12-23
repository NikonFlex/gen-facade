#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
export PATH=/root/dev/gen-facade/.venv/bin:$PATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
p=tools/hybrid/gf825
d=outputs/gf825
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
 echo "Для повтора используйте отдельное дерево без outputs/gf825" >&2
 exit 1
fi
dir="$d/series"
src=tools/hybrid/fresh/arch37
studio=/root/dev/gen-facade-30/tmp/gf31/site
mkdir -p "$dir"/{source,pool}
(
 export GF37_FINAL=1
 sh "$src/parallel.sh" "$src/pool.mjs" "$studio" "$dir/pool" 611000 3 >"$dir/pool.log" 2>&1
 sh "$src/parallel.sh" "$src/source.mjs" "$studio" "$dir/pool" "$dir/source" >"$dir/source.log" 2>&1
)
sha256sum docs/hybrid/gf825/protocol.md "$p"/{run.mjs,features.mjs,learn.py} tools/hybrid/gf824/{shadows,run,install,shutters,wall}.mjs > "$d/inputs.sha256"
shards run train
sha256sum --quiet -c "$d/inputs.sha256"
sha256sum "$d"/train/*.json > "$d/train.sha256"
python3 -m tools.hybrid.gf825.learn train
sha256sum "$d"/{fit.json,weights.pt} > "$d/fit.sha256"
sha256sum --quiet -c "$d"/{inputs,train,fit}.sha256
shards run menu
python3 -m tools.hybrid.gf825.learn predict
node "$p/order.mjs"
sha256sum "$d"/menu/*.json "$d"/{order,scores}.json "$p/order.mjs" > "$d/order.sha256"
shards run test
sha256sum "$d"/test/*.json > "$d/test.sha256"
sha256sum --quiet -c "$d"/{inputs,train,fit,order,test}.sha256
shards audit audit
test "$(cat "$d"/audit-*.log | grep -c '"ok":true')" = 48
node "$p/report.mjs"
node "$p/diagnose.mjs"
node "$p/gallery.mjs"
test -s "$d/index.html"
/usr/bin/python3 tests/gf825_browser.py
sha256sum --quiet -c "$d"/{inputs,train,fit,order,test}.sha256
