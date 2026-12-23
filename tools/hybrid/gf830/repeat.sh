#!/usr/bin/env bash
cd "$(dirname "$0")/../../.." || exit 1
set -euo pipefail
export PATH=/root/dev/gen-facade/.venv/bin:$PATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
p=tools/hybrid/gf830
d=outputs/gf830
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
 echo "Для повтора используйте отдельное дерево без outputs/gf830" >&2
 exit 1
fi
mkdir "$d"
sha256sum --quiet -c outputs/gf829/{inputs,train,fit,selection,order,test}.sha256
src=tools/hybrid/fresh/arch37
studio=/root/dev/gen-facade-30/tmp/gf31/site
export GF37_FINAL=1
for series in 651 661; do
 dir="$d/$series"
 mkdir -p "$dir"/{source,pool}
 # 651000-h37 repeats an outline in training. Replay the replacement directly.
 start=661000
 if [[ "$series" = 651 ]]; then start=651050; fi
 sh "$src/parallel.sh" "$src/pool.mjs" "$studio" "$dir/pool" "$start" 0 >"$dir/pool.log" 2>&1
 sh "$src/parallel.sh" "$src/source.mjs" "$studio" "$dir/pool" "$dir/source" >"$dir/source.log" 2>&1
done
sha256sum docs/hybrid/gf830/protocol.md "$p"/{learn.py,reserve.mjs} tools/hybrid/gf829/{data,features,run}.mjs > "$d/inputs.sha256"
python3 -m tools.hybrid.gf830.learn train --root "$d"
sha256sum "$d"/{fit.json,weights.pt} > "$d/fit.sha256"
node "$p/reserve.mjs" > "$d/reserve.log"
sha256sum "$p/run.mjs" "$d"/{651,661}/source/houses/*/{project,plan}.json > "$d/selection.sha256"
shards run menu
test "$(cat "$d"/menu-*.log | wc -l)" = 96
python3 -m tools.hybrid.gf830.learn predict --root "$d"
node "$p/run.mjs" order > "$d/order.log"
test ! -e "$d/test"
sha256sum "$d"/menu/*.json "$d"/{order,scores}.json > "$d/order.sha256"
sha256sum --quiet -c "$d"/{inputs,fit,selection,order}.sha256
python3 -m tools.hybrid.gf830.stress
sha256sum docs/hybrid/gf830/stress.md "$d/alternate.json" > "$d/stress.sha256"
sha256sum "$p"/{audit,report,stress,gallery,fold}.mjs "$p"/stress.py > "$d/analysis.sha256"
shards run test
test "$(cat "$d"/test-*.log | wc -l)" = 96
sha256sum "$d"/test/*.json > "$d/test.sha256"
sha256sum --quiet -c "$d"/{inputs,fit,selection,order,test,stress,analysis}.sha256
shards audit audit
test "$(grep -h '"ok":true' "$d"/audit-*.log | wc -l)" = 96
node "$p/stress.mjs"
node "$p/report.mjs" summary
node "$p/fold.mjs"
shards report frames
node "$p/report.mjs" assemble
node "$p/gallery.mjs"
test -s "$d/index.html"
/usr/bin/python3 tests/gf830_browser.py
sha256sum --quiet -c "$d"/{inputs,fit,selection,order,test,stress,analysis}.sha256
