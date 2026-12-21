#!/bin/sh
set -eu
dest=${1:?Нужен новый каталог}
start=${2:-371000}
rotation=${3:-0}
src=tools/hybrid/fresh/arch37
mkdir "$dest" "$dest/pool"
node "$src/controls.mjs" "$dest" "$start" "$rotation"
sh "$src/parallel.sh" "$src/pool.mjs" "${STUDIO31:-tmp/gf31/site}" "$dest/pool" "$start" "$rotation"
sh "$src/derive.sh" "$dest"
if [ "${GF37_FINAL:-0}" = 1 ]; then node "$src/auditFinal.mjs" "$dest"; fi
python3 -m tools.hybrid.fresh.arch37.release encode "$dest"
cp -R "$dest/source/studio" "$dest/work/"
"${BROWSER_PYTHON:-python3}" tools/hybrid/fresh/corpus33/shoot.py "$dest/work"
python3 -m tools.hybrid.fresh.arch37.release publish "$dest"
mv "$dest/work" "$dest/site"
