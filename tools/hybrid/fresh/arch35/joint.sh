#!/bin/sh
set -eu
dest=${1:?Нужен новый каталог}
src=tools/hybrid/fresh/arch35
mkdir "$dest"
sh "$src/jointPool.sh" "$dest/trials"
node "$src/jointSite.mjs" "${STUDIO31:-tmp/gf31/site}" "${ATLAS35:-tmp/gf35/site}" "$dest/trials" "$dest/site"
node "$src/jointSummary.mjs" "$dest/site" > "$dest/joint-results.json"
"${BROWSER_PYTHON:-python3}" tools/hybrid/fresh/corpus33/shoot.py "$dest/site"
python3 -m tools.hybrid.fresh.arch35.release "$dest/site"
