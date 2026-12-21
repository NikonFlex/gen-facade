#!/bin/sh
set -eu
dest=${1:?Нужна рабочая папка}
studio=${STUDIO31:-tmp/gf31/site}
src=tools/hybrid/fresh/arch37
bridge=tools/hybrid/fresh/corpus36
mkdir "$dest/source"
sh "$src/parallel.sh" "$src/source.mjs" "$studio" "$dest/pool" "$dest/source"
node "$bridge/scene.mjs" "$studio" "$dest/source" "$dest/raw"
node "$bridge/light.mjs" "$dest/source" "$dest/raw" "$dest/light.json"
