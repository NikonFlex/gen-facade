#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
export PATH=/root/dev/gen-facade/.venv/bin:$PATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
unset GF824_ROWS
d=outputs/gf824
p=tools/hybrid/gf824
if [[ -e "$d" ]]; then
 echo "Для повтора используйте отдельное дерево без outputs/gf824" >&2
 exit 1
fi
sha256sum --quiet -c outputs/gf823/{inputs,rows}.sha256 outputs/gf822/{inputs,series}.sha256
mkdir "$d"
sha256sum docs/hybrid/gf824/protocol.md "$p"/{install,run,shadows,wall,shutters,audit}.mjs > "$d/inputs.sha256"
shards() {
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
shards run
sha256sum "$d"/rows/*.json > "$d/rows.sha256"
shards audit
test "$(cat "$d"/audit-*.log | wc -l)" = 48
sha256sum --quiet -c "$d"/{inputs,rows}.sha256
node "$p/report.mjs"
node "$p/gallery.mjs"
test -s "$d/index.html"
/usr/bin/python3 tests/gf823_browser.py "$d/index.html" "$d/example.png"
sha256sum --quiet -c "$d"/{inputs,rows}.sha256 outputs/gf823/{inputs,rows}.sha256 outputs/gf822/{inputs,series}.sha256
