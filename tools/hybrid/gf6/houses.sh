#!/bin/sh
set -eu
dest=outputs/gf6/series461
src=tools/hybrid/fresh/arch37
studio=/root/dev/gen-facade-30/tmp/gf31/site
export GF37_FINAL=1
mkdir "$dest" "$dest/pool" "$dest/source"
sh "$src/parallel.sh" "$src/pool.mjs" "$studio" "$dest/pool" 461000 1
sh "$src/parallel.sh" "$src/source.mjs" "$studio" "$dest/pool" "$dest/source"
