#!/usr/bin/env bash
# Требуются артефакты GF8.5, две локальные модели и окружение из отчёта.
set -euo pipefail
cd "$(dirname "$0")/../../.."
out=outputs/gf86
[[ ! -e "$out" ]] || { echo "Для повтора используйте отдельное дерево без $out" >&2; exit 1; }
: "${GF85_MEM:?Каталог с qwen/ из GF8.5}" "${GF86_MEM:?Каталог SmolVLM}"
test -s "$GF85_MEM/qwen/model.safetensors"
test -s "$GF86_MEM/model.safetensors"
test -s outputs/gf85/web/studio/index.html
export PATH="/root/dev/gen-facade/.venv/bin:$PATH" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 GF85_THREADS=3
p=tools/hybrid/gf86
mkdir "$out"
python -m tools.hybrid.gf85.verify
python -u -m tools.hybrid.gf86.review
node "$p/expand.mjs" h{01..30}
node "$p/expand.mjs" h{01..30}
node "$p/report.mjs"
node "$p/locks.mjs"
node "$p/repair.mjs"
node "$p/repair.mjs"
python -m tools.hybrid.gf86.critic --export
python -u -m tools.hybrid.gf86.critic
python -m tools.hybrid.gf86.describe
python -m tools.hybrid.gf86.verify
node "$p/gallery.mjs"
python -m tools.hybrid.gf86.pack
/usr/bin/python3 tests/gf86gallery_browser.py
