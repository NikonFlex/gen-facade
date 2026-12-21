#!/bin/sh
# Default: rebuild from the reviewed joint series. An explicit seed builds the inputs too.
set -eu
dest=${1:?Нужен новый каталог}
src=tools/hybrid/fresh/corpus36
studio=${STUDIO31:-tmp/gf31/site}
source=${JOINT35:-tmp/gf35/safe}
mkdir "$dest"
if [ "$#" -gt 1 ]; then
 sh "$src/architect.sh" "$dest" "$2"
 source="$dest/source"
fi
node "$src/scene.mjs" "$studio" "$source" "$dest/raw"
node "$src/light.mjs" "$source" "$dest/raw" "$dest/light.json"
python3 -m tools.hybrid.fresh.corpus36.build "$dest/raw" "$dest/work"
cp -R "$source/studio" "$dest/work/"
"${BROWSER_PYTHON:-python3}" tools/hybrid/fresh/corpus33/shoot.py "$dest/work"
python3 -m tools.hybrid.fresh.corpus36.publish "$source" "$dest/work"
mv "$dest/work" "$dest/site"
