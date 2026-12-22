#!/usr/bin/env bash
# Исходная Студия GF8.4 и локальные веса по разделу «Повтор» отчёта.
set -euo pipefail
cd "$(dirname "$0")/../../.."
out=outputs/gf85
[[ ! -e "$out" ]] || { echo "Для повтора используйте отдельное дерево без $out" >&2; exit 1; }
: "${GF85_MEM:?Укажите временный каталог с qwen/ и clip/}"
[[ ! -e "$GF85_MEM/series" ]]
test -s outputs/gf84/web/studio/index.html
export PATH="/root/dev/gen-facade/.venv/bin:$PATH" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 GF85_THREADS=3
(
 cd "$GF85_MEM"
 sha256sum -c <<'HASHES'
f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b  qwen/model.safetensors
a63082132ba4f97a80bea76823f544493bffa8082296d62d71581a4feff1576f  clip/pytorch_model.bin
HASHES
)
mkdir "$out"
p=tools/hybrid/gf85
export GF37_FINAL=1
src=tools/hybrid/fresh/arch37
studio=/root/dev/gen-facade-30/tmp/gf31/site
dir="$GF85_MEM/series"
mkdir "$dir" "$dir/pool" "$dir/source"
sh "$src/parallel.sh" "$src/pool.mjs" "$studio" "$dir/pool" 491000 1
sh "$src/parallel.sh" "$src/source.mjs" "$studio" "$dir/pool" "$dir/source"
for id in h{01..30}; do
 mkdir -p "$out/houses/$id"
 cp "$dir/source/houses/$id/"{project,card,audit,plan}.json "$out/houses/$id/"
done
sha256sum "$out"/houses/*/*.json "$p"/*.{mjs,py,json} docs/hybrid/gf85/protocol.md >"$out/source.sha256"
node "$p/engine.mjs" h{01..30}
node "$p/audit.mjs" h{01..30} >"$out/audit.jsonl"
for stage in 1 2 3; do python -u -m tools.hybrid.gf85.agents "$stage"; done
python -m tools.hybrid.gf85.verify
python -u -m tools.hybrid.gf85.vision h{01..30}
node "$p/report.mjs"
node "$p/effects.mjs"
python -m tools.hybrid.gf85.vision --gallery
node "$p/daylight.mjs"
node "$p/daylight.mjs"
node "$p/gallery/build.mjs"
/usr/bin/python3 tests/gf85gallery_browser.py
python -m tools.hybrid.gf85.pack
sha256sum --quiet -c "$out/source.sha256"
