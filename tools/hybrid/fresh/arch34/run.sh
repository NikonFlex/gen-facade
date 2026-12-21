#!/bin/sh
set -eu
dest=${1:?Нужен новый каталог}
src=tools/hybrid/fresh/arch34
studio=${STUDIO31:-tmp/gf31/site}
mkdir "$dest"
node "$src/build.mjs" "$studio" "$dest" 0/3 &
first=$!
node "$src/build.mjs" "$studio" "$dest" 1/3 &
second=$!
node "$src/build.mjs" "$studio" "$dest" 2/3
wait "$first"
wait "$second"
node "$src/build.mjs" "$studio" "$dest" finish
"${BROWSER_PYTHON:-python3}" tools/hybrid/fresh/corpus33/shoot.py "$dest/site"
python3 -m tools.hybrid.fresh.arch34.release "$dest/site"
