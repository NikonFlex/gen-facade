#!/usr/bin/env bash
cd "$(dirname "$0")/../../.." || exit 1
export GF37_FINAL=1
set -eu
src=tools/hybrid/fresh/arch37
studio=/root/dev/gen-facade-30/tmp/gf31/site
for spec in 701000:1 711000:2 721000:3; do
  d=outputs/gf9/${spec%:*}
  mkdir -p "$d"/{pool,source}
  sh "$src/parallel.sh" "$src/pool.mjs" "$studio" "$d/pool" "${spec%:*}" "${spec#*:}" >"$d/pool.log" 2>&1
  sh "$src/parallel.sh" "$src/source.mjs" "$studio" "$d/pool" "$d/source" >"$d/source.log" 2>&1
  tail -2 "$d/source.log"
done
