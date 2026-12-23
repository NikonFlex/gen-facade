#!/usr/bin/env bash
cd "$(dirname "$0")/../../.." || exit 1
set -euo pipefail
export PATH=/root/dev/gen-facade/.venv/bin:$PATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
p=tools/hybrid/gf832
d=outputs/gf832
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
 echo "Для повтора используйте отдельное дерево без outputs/gf832" >&2
 exit 1
fi
# Replay the two retained source pools. The reserve replaces one duplicate outline.
src=tools/hybrid/fresh/arch37
studio=/root/dev/gen-facade-30/tmp/gf31/site
export GF37_FINAL=1
for series in 681000 681050; do
 dir="$d/excluded-$series"
 mkdir -p "$dir"/{source,pool}
 sh "$src/parallel.sh" "$src/pool.mjs" "$studio" "$dir/pool" "$series" 0 >"$dir/pool.log" 2>&1
 sh "$src/parallel.sh" "$src/source.mjs" "$studio" "$dir/pool" "$dir/source" >"$dir/source.log" 2>&1
done
mkdir "$d/train"
cp outputs/gf831/{train,test}/*.json "$d/train/"
test "$(ls "$d/train" |wc -l)" = 108
sha256sum "$d"/train/*.json "$p/learn.py" > "$d/train.sha256"
python3 -m tools.hybrid.gf832.learn train --root "$d"
sha256sum "$d"/{fit.json,weights.pt} > "$d/fit.sha256"
mkdir -p "$d/control/train"
cp "$d/train"/*.json "$d/control/train/"
python3 -m tools.hybrid.gf829.learn train --root "$d/control"
sha256sum "$d"/control/{fit.json,weights.pt} > "$d/control.sha256"
node "$p/base.mjs" check
mkdir "$d/old"
sha256sum "$p/base.mjs" "$d"/excluded-6810{00,50}/source/houses/*/{project,plan}.json > "$d/inputs.sha256"
shards base old
sha256sum "$d"/old/*.json > "$d/old.sha256"
sha256sum docs/hybrid/gf832/protocol.md "$p"/{run,rail,local}.mjs > "$d/search.sha256"
mkdir "$d/menu"
shards run menu
test "$(ls "$d/menu" |wc -l)" = 48
sha256sum "$d"/menu/*.json > "$d/menu.sha256"
sha256sum --quiet -c "$d"/{inputs,train,old,fit,menu,search,control}.sha256
mkdir "$d/control/menu"
cp "$d/menu"/*.json "$d/control/menu/"
python3 -m tools.hybrid.gf829.learn predict --root "$d/control"
python3 -m tools.hybrid.gf832.learn predict --root "$d"
node "$p/run.mjs" order
test ! -e "$d/test"
sha256sum "$d"/{scores,order}.json "$d"/control/{scores,order}.json > "$d/order.sha256"
mkdir "$d/test"
shards run test
test "$(ls "$d/test" |wc -l)" = 48
sha256sum "$d"/test/*.json > "$d/test.sha256"
sha256sum "$p"/{audit,report,metrics,gallery}.mjs > "$d/analysis.sha256"
shards audit audit
test "$(grep -h '"ok":true' "$d"/audit-*.log |wc -l)" = 48
mkdir "$d/frames"
shards report frames
node "$p/report.mjs" assemble
node "$p/gallery.mjs"
test -s "$d/index.html"
/usr/bin/python3 tests/gf832_browser.py
sha256sum --quiet -c "$d"/{inputs,train,old,fit,menu,search,control,order,test,analysis}.sha256
node --input-type=module <<'JS' > "$d/development.log"
import {read,propose32,measure} from './tools/hybrid/gf832/run.mjs';
import {panel} from './tools/hybrid/gf831/base.mjs';
const ids=read('outputs/gf831/budget.json').causes.decor;
for(const item of panel().filter(i=>ids.includes(i.id))){
 const doc=propose32(item,read('outputs/gf831/old/'+item.id+'.json'));
 const rows=doc.rows.slice(doc.baseline);
 const tests=rows.length?measure(item,{...doc,rows}).rows:[];
 console.log(JSON.stringify({id:item.id,tried:rows.length,passed:tests.filter(t=>t.ok).length,first:tests.findIndex(t=>t.ok),reasons:[...new Set(tests.filter(t=>!t.ok).map(r=>r.reason))]}));
}
JS
