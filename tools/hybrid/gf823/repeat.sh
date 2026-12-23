#!/usr/bin/env bash
# Requires the local simulator 3.7, GF8.21 sources and the GF8.22 run.
cd "$(dirname "$0")/../../.." || exit 1
export PATH=/root/dev/gen-facade/.venv/bin:$PATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
unset GF822_ROWS GF823_ROWS GF823_OUT GF823_COUNT
set -euo pipefail
d=outputs/gf823
p=tools/hybrid/gf823
if [[ -e "$d" ]]; then
 echo "Для повтора используйте отдельное дерево без outputs/gf823" >&2
 exit 1
fi
sha256sum --quiet -c outputs/gf822/{inputs,series}.sha256
mkdir "$d"
sha256sum docs/hybrid/gf823/protocol.md "$p"/{run,catalogue,quality}.mjs > "$d/inputs.sha256"
run_shards() {
 local name=$1
 local -a pids=()
 local rc=0
 for i in 0 1 2; do
  node "$p/$name.mjs" "$i" 3 >"$d/$name-$i.log" 2>&1 &
  pids+=("$!")
 done
 for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
 test "$rc" = 0
}
run_shards run
sha256sum --quiet -c "$d/inputs.sha256"
sha256sum "$d"/rows/*.json > "$d/rows.sha256"
run_shards audit
wc -l "$d"/audit-*.log
sha256sum --quiet -c "$d"/{inputs,rows}.sha256
node "$p/details.mjs"
node "$p/report.mjs"
node "$p/gallery.mjs"
test -s "$d/index.html"
/usr/bin/python3 tests/gf823_browser.py
sha256sum --quiet -c "$d"/{inputs,rows}.sha256 outputs/gf822/{inputs,series}.sha256
