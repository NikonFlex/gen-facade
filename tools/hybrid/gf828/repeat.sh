#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
export PATH=/root/dev/gen-facade/.venv/bin:$PATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
p=tools/hybrid/gf828
d=outputs/gf828
o=outputs/gf827
test ! -e "$d" || { echo "Для повтора используйте отдельное дерево без $d" >&2; exit 1; }
sha256sum --quiet -c "$o"/{inputs,order,test}.sha256
mkdir "$d"
sha256sum "$o/details.json" "$o/gallery.json" "$p"/{run,choice,install}.mjs docs/hybrid/gf828/protocol.md > "$d/inputs.sha256"
node "$p/run.mjs" > "$d/run.log"
test "$(wc -l < "$d/run.log")" = 96
sha256sum "$d"/rows/*.json > "$d/rows.sha256"
pids=()
for i in 0 1 2; do
 node "$p/audit.mjs" "$i" 3 > "$d/audit-$i.log" 2>&1 &
 pids+=("$!")
done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
test "$rc" = 0
test "$(grep -h -c '"ok":true' "$d"/audit-*.log | awk '{n+=$1} END{print n}')" = 96
sha256sum --quiet -c "$d"/{inputs,rows}.sha256
node "$p/report.mjs"
node "$p/gallery.mjs"
test -s "$d/index.html"
/usr/bin/python3 tests/gf828_browser.py
sha256sum --quiet -c "$o"/{inputs,order,test}.sha256 "$d"/{inputs,rows}.sha256
