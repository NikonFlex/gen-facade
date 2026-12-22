#!/bin/sh
# New, prospectively generated 3.7 houses. Run from repository root.
set -eu
series=${1:-441}
case "$series" in
 441) rotation=5 ;;
 451) rotation=0 ;;
 *) exit 2 ;;
esac
dest=outputs/series$series
src=tools/hybrid/fresh/arch37
studio=/root/dev/gen-facade-30/tmp/gf31/site
export GF37_FINAL=1
mkdir "$dest" "$dest/pool" "$dest/source"
sh "$src/parallel.sh" "$src/pool.mjs" "$studio" "$dest/pool" "${series}000" "$rotation"
sh "$src/parallel.sh" "$src/source.mjs" "$studio" "$dest/pool" "$dest/source"
