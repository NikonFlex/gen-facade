#!/usr/bin/env bash
# Requires the local simulator 3.7, GF8.21 series 601 and trained change.pt.
cd "$(dirname "$0")/../../.." || exit 1
export PATH=/root/dev/gen-facade/.venv/bin:$PATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
set -euo pipefail
d=outputs/gf822
p=tools/hybrid/gf822
if [[ -e "$d" ]]; then
 echo "Для повтора используйте отдельное дерево без outputs/gf822" >&2
 exit 1
fi
test -s outputs/gf821/change.pt
test -d outputs/gf821/series/source/houses/h48
mkdir -p "$d"
sha256sum docs/hybrid/gf822/protocol.md "$p"/{menu,quality,shutters,run,frames}.mjs "$p"/vision.py outputs/gf821/change.pt > "$d/inputs.sha256"
pids=()
for i in 0 1 2; do
 node "$p/run.mjs" "$i" 3 >"$d/run-$i.log" 2>&1 &
 pids+=("$!")
done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
test "$rc" = 0
sha256sum --quiet -c "$d/inputs.sha256"
sha256sum "$d"/{rows,eyes}/*.json > "$d/series.sha256"
python3 -m tools.hybrid.gf822.vision
node "$p/report.mjs"
node "$p/gallery.mjs"
/usr/bin/python3 tests/gf822_browser.py
sha256sum --quiet -c "$d"/{inputs,series}.sha256
node "$p/steps.mjs"
pids=()
for i in 0 1 2; do
 node tools/hybrid/gf822/audit.mjs "$i" 3 >"$d/audit-$i.log" 2>&1 &
 pids+=("$!")
done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
test "$rc" = 0
wc -l "$d"/audit-*.log
sha256sum --quiet -c "$d"/{inputs,series}.sha256
