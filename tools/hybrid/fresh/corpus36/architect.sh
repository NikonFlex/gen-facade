#!/bin/sh
# Regenerate the architectural sources, without staging intermediate WebP galleries.
set -eu
dest=${1:?Нужна рабочая папка}
seed=${2:?Нужно начальное зерно}
a=tools/hybrid/fresh/arch35
studio=${STUDIO31:-tmp/gf31/site}
sh "$a/pool.sh" "$dest/batch" "$seed"
node "$a/publish.mjs" "$studio" "$dest/batch" "$dest/first"
node "$a/annex.mjs" "$studio" "${ATLAS34:-tmp/gf34/atlas/site}" "$dest/first/annex"
ATLAS35="$dest/first" sh "$a/jointPool.sh" "$dest/trials"
node "$a/jointSite.mjs" "$studio" "$dest/first" "$dest/trials" "$dest/source"
