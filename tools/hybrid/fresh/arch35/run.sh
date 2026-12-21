#!/bin/sh
set -eu
dest=${1:?Нужен новый каталог}
src=tools/hybrid/fresh/arch35
studio=${STUDIO31:-tmp/gf31/site}
prev=${ATLAS34:-tmp/gf34/atlas/site}
mkdir "$dest"
sh "$src/pool.sh" "$dest/batch"
node "$src/publish.mjs" "$studio" "$dest/batch" "$dest/site"
node "$src/annex.mjs" "$studio" "$prev" "$dest/site/annex"
node "$src/summary.mjs" "$dest/site" > "$dest/results.json"
"${BROWSER_PYTHON:-python3}" tools/hybrid/fresh/corpus33/shoot.py "$dest/site"
python3 -m tools.hybrid.fresh.arch35.release "$dest/site"
