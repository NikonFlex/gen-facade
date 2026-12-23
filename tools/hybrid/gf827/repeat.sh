#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
export PATH=/root/dev/gen-facade/.venv/bin:$PATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
p=tools/hybrid/gf827
d=outputs/gf827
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
 echo "Для повтора используйте отдельное дерево без outputs/gf827" >&2
 exit 1
fi
dir="$d/series"
src=tools/hybrid/fresh/arch37
studio=/root/dev/gen-facade-30/tmp/gf31/site
mkdir -p "$dir"/{source,pool}
(
 export GF37_FINAL=1
 sh "$src/parallel.sh" "$src/pool.mjs" "$studio" "$dir/pool" 631050 5 >"$dir/pool.log" 2>&1
 sh "$src/parallel.sh" "$src/source.mjs" "$studio" "$dir/pool" "$dir/source" >"$dir/source.log" 2>&1
)
old=outputs/gf826
sha256sum --quiet -c "$old"/{fit,test,inputs}.sha256
cp "$old"/{fit.json,weights.pt} "$d"/
sha256sum docs/hybrid/gf827/protocol.md "$p"/{run,half,install,step}.mjs "$d"/{fit.json,weights.pt} tools/hybrid/gf825/{run.mjs,features.mjs,learn.py} tools/hybrid/gf826/{run,install,shade,pilaster,guard}.mjs > "$d/inputs.sha256"
shards run menu
sha256sum --quiet -c "$d"/inputs.sha256
python3 -m tools.hybrid.gf825.learn predict --root "$d"
node "$p/run.mjs" order
sha256sum "$d"/menu/*.json "$d"/{order,scores}.json > "$d/order.sha256"
sha256sum --quiet -c "$d"/{inputs,order}.sha256
shards run test
sha256sum "$d"/test/*.json > "$d/test.sha256"
sha256sum --quiet -c "$d"/{inputs,order,test}.sha256
shards audit audit
test "$(cat "$d"/audit-*.log | grep -c '"ok":true')" = 96
node "$p/report.mjs"
node "$p/details.mjs"
node "$p/gallery.mjs"
test -s "$d/index.html"
/usr/bin/python3 tests/gf827_browser.py
sha256sum --quiet -c "$d"/{inputs,order,test}.sha256
