#!/usr/bin/env bash
cd "$(dirname "$0")/../../.." || exit 1

set -euo pipefail
export PATH=/root/dev/gen-facade/.venv/bin:$PATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
p=tools/hybrid/gf833
d=outputs/gf833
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

if [[ -e "$d" ]];then
 echo "Для повтора используйте отдельное дерево без outputs/gf833" >&2
 exit 1
fi

src=tools/hybrid/fresh/arch37
studio=/root/dev/gen-facade-30/tmp/gf31/site
export GF37_FINAL=1
mkdir -p "$d"/{pool,source}
sh "$src/parallel.sh" "$src/pool.mjs" "$studio" "$d/pool" 691000 0 >"$d/pool.log" 2>&1
sh "$src/parallel.sh" "$src/source.mjs" "$studio" "$d/pool" "$d/source" >"$d/source.log" 2>&1

node "$p/data.mjs" sample
sha256sum "$d/sample.json" "$p/data.mjs" > "$d/inputs.sha256"
shards data first
test "$(ls "$d/first"|wc -l)" = 48
sha256sum "$d"/first/*.json > "$d/first.sha256"

sha256sum "$p"/{run,location}.mjs tools/hybrid/gf832/learn.py docs/hybrid/gf833/protocol.md > "$d/search.sha256"
shards run train
test "$(ls "$d/train"|wc -l)" = 156
sha256sum "$d"/{train,control/train}/*.json > "$d/train.sha256"
python3 -m tools.hybrid.gf832.learn train --root "$d/control"
python3 -m tools.hybrid.gf832.learn train --root "$d"
mkdir -p "$d/old"
cp outputs/gf832/{weights.pt,fit.json} "$d/old/"
sha256sum "$d"/{,old/,control/}{weights.pt,fit.json} > "$d/fit.sha256"

shards run menu
test "$(ls "$d/menu" |wc -l)" = 48
sha256sum "$d"/{menu,control/menu,old/menu}/*.json > "$d/menu.sha256"

sha256sum --quiet -c "$d"/{inputs,train,search,first,fit,menu}.sha256
python3 -m tools.hybrid.gf832.learn predict --root "$d/old"
python3 -m tools.hybrid.gf832.learn predict --root "$d/control"
python3 -m tools.hybrid.gf832.learn predict --root "$d"
node "$p/run.mjs" order
test ! -e "$d/test"
sha256sum "$d"/{old/,control/,}scores.json "$d/order.json" > "$d/order.sha256"
shards run test
test "$(ls "$d/test"|wc -l)" = 48
sha256sum "$d"/test/*.json > "$d/test.sha256"

shards audit audit
test "$(grep -h '"ok":true' "$d"/audit-*.log | wc -l)" = 48

node "$p/report.mjs" stats
shards report frames
node "$p/report.mjs" assemble
node "$p/gallery.mjs"
test -s "$d/index.html"
/usr/bin/python3 tests/gf833_browser.py

sha256sum --quiet -c "$d"/{inputs,train,search,first,fit,menu,order,test}.sha256
