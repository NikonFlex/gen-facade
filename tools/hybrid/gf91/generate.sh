#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
export GF37_FINAL=1
src=tools/hybrid/fresh/arch37
studio=/root/dev/gen-facade-30/tmp/gf31/site
for spec in 731000:0 741000:1 751000:2; do
  dir=outputs/gf91/${spec%:*}
  mkdir -p "$dir"
  for stage in pool source; do
    mkdir "$dir/$stage"
    args=("$dir/pool" "$dir/source")
    if [[ $stage == pool ]]; then args=("$dir/pool" "${spec%:*}" "${spec#*:}"); fi
    sh "$src/parallel.sh" "$src/$stage.mjs" "$studio" "${args[@]}" >"$dir/$stage.log" 2>&1
    tail -2 "$dir/$stage.log"
  done
done
