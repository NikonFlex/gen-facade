#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
p=tools/hybrid/gf82
out=outputs/gf82
[[ ! -e "$out" ]] || { echo "Для повтора используйте отдельное рабочее дерево с домами GF7" >&2; exit 1; }
test -s outputs/gf7/series471/source/houses/h48/project.json
mkdir -p "$out"
unset GF82_ROWS
sed 's@gf6/series461@gf82/series481@g;s/461000/481000/g' tools/hybrid/gf6/houses.sh | sh
sha256sum docs/hybrid/gf82/protocol.md "$p"/*.mjs "$p"/gallery/* \
  tools/hybrid/gf8/{engine,actions}.mjs tools/hybrid/gf8/linked/{options,belt,drain}.mjs \
  outputs/gf7/series471/source/houses/h{01..48}/{project,plan,card,audit}.json \
  "$out"/series481/source/houses/h{01..12}/{project,plan,card,audit}.json > "$out/frozen.sha256"

run_series() {
 local tool=$1 series=$2 batch=$3 first pid
 local -a pids=()
 local code=0
 for first in 1 "$((batch+1))" "$((2*batch+1))"; do
  local -a ids=()
  for ((k=first;k<first+batch;k++)); do
   ids+=("$(printf '%s-h%02d' "$series" "$k")")
  done
  node "$p/$tool.mjs" "${ids[@]}" > "$out/$tool-$series-$first.log" &
  pids+=("$!")
 done
 for pid in "${pids[@]}"; do wait "$pid" || code=1; done
 ((code==0))
}
for stage in run audit; do
 run_series "$stage" 471 16
 run_series "$stage" 481 4
 sha256sum --quiet -c "$out/frozen.sha256"
done
sha256sum "$out"/rows/*.json > "$out/rows.sha256"
node "$p/report.mjs"
node "$p/gallery/build.mjs"
node --test tests/gf82-*.test.mjs
/usr/bin/python3 tests/gf82gallery_browser.py "$out/web" "$out/shot.png" | tee "$out/browser.log"
grep -q 'GF8.2 PLAYWRIGHT OK (60 houses)' "$out/browser.log"
sha256sum --quiet -c "$out/rows.sha256" "$out/frozen.sha256"
