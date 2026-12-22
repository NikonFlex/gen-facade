set -eu
dest=outputs/final431
export STUDIO31=${STUDIO31:-/root/dev/gen-facade-30/tmp/gf31/site} GF37_FINAL=1
src=tools/hybrid/fresh/arch37
mkdir "$dest" "$dest/pool"
node "$src/controls.mjs" "$dest" 431000 4
sh "$src/parallel.sh" "$src/pool.mjs" "$STUDIO31" "$dest/pool" 431000 4
sh "$src/derive.sh" "$dest"
node "$src/auditFinal.mjs" "$dest"
python3 -c 'from pathlib import Path; from tools.hybrid.gf41.external import encode; encode(Path("outputs/final431"))'
