#!/usr/bin/env bash
cd "$(dirname "$0")/../../.." || exit 1
set -euo pipefail
export PATH=/root/dev/gen-facade/.venv/bin:$PATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
p=tools/hybrid/gf831
d=outputs/gf831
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
 echo "Для повтора используйте отдельное дерево без outputs/gf831" >&2
 exit 1
fi
# Two contours in 671000 duplicated older houses. Replay the replacement directly.
src=tools/hybrid/fresh/arch37
studio=/root/dev/gen-facade-30/tmp/gf31/site
export GF37_FINAL=1
for series in 671; do
 dir="$d/$series"
 mkdir -p "$dir"/{source,pool}
 sh "$src/parallel.sh" "$src/pool.mjs" "$studio" "$dir/pool" 671050 0 >"$dir/pool.log" 2>&1
 sh "$src/parallel.sh" "$src/source.mjs" "$studio" "$dir/pool" "$dir/source" >"$dir/source.log" 2>&1
done
sha256sum docs/hybrid/gf831/protocol.md "$p"/{base,install,risks}.mjs "$d"/671/source/houses/*/{project,plan}.json > "$d/inputs.sha256"
shards base old
sha256sum "$d"/old/*.json > "$d/old.sha256"
sha256sum "$p/search.mjs" tools/hybrid/gf829/learn.py > "$d/search.sha256"
shards search train
test "$(cat "$d"/train-*.log|wc -l)" = 60
sha256sum "$d"/train/*.json > "$d/train.sha256"
python3 -m tools.hybrid.gf829.learn train --root "$d"
sha256sum "$d"/{fit.json,weights.pt} > "$d/fit.sha256"
shards search menu
test "$(cat "$d"/menu-*.log|wc -l)" = 48
sha256sum "$d"/menu/*.json > "$d/menu.sha256"
sha256sum "$p"/{audit,report,budget,gallery}.mjs > "$d/analysis.sha256"
sha256sum --quiet -c "$d"/{inputs,train,old,fit,menu,search}.sha256
python3 -m tools.hybrid.gf829.learn predict --root "$d"
node "$p/search.mjs" order
test ! -e "$d/test"
sha256sum "$d"/{scores,order}.json > "$d/order.sha256"
shards search test
test "$(cat "$d"/test-*.log|wc -l)" = 48
sha256sum "$d"/test/*.json > "$d/test.sha256"
shards audit audit
test "$(grep -h '"ok":true' "$d"/audit-*.log|wc -l)" = 48
shards report frames
node "$p/report.mjs" assemble
node "$p/budget.mjs"
node "$p/gallery.mjs"
test -s "$d/index.html"
/usr/bin/python3 tests/gf831_browser.py
sha256sum --quiet -c "$d"/{inputs,train,old,fit,menu,search,order,test,analysis}.sha256
