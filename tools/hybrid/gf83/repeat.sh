#!/usr/bin/env bash
# Execute from a clean worktree with GF8.2, Studio 3.7 and the local model available.
set -euo pipefail
cd "$(dirname "$0")/../../.."
export PATH="/root/dev/gen-facade/.venv/bin:$PATH"
export HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false OPENBLAS_NUM_THREADS=1
out=outputs/gf83
src=tools/hybrid/gf83
ids=(471-h{01..48} 481-h{01..12})
if [[ -e "$out" ]]; then
  echo "Уже есть $out. Для повтора нужно отдельное рабочее дерево." >&2
  exit 1
fi
sha256sum --quiet -c outputs/gf82/{frozen,rows}.sha256
test -s outputs/gf82/web/data.json
mkdir -p "$out"
sha256sum docs/hybrid/gf83/protocol.md "$src"/{run,check,flow}.mjs > "$out/frozen.sha256"
GF83_ROWS="$out/rows" node "$src/run.mjs" "${ids[@]}"
sha256sum "$src/agents.py" docs/hybrid/gf83/agents.md "$out"/rows/*.json > "$out/agents.sha256"
node "$src/local.mjs" "${ids[@]}" > "$out/local.log"
GF83_ROWS="$out/local" node "$src/audit.mjs" "${ids[@]}" > "$out/local-audit.jsonl"
python3 -u -m tools.hybrid.gf83.agents | tee "$out/qwen.log"
python3 -m tools.hybrid.gf83.verify_agents
node "$src/report.mjs"
node "$src/gallery/build.mjs"
test -s "$out/web/data.json"
/usr/bin/python3 tests/gf83gallery_browser.py "$out/web" "$out/shot.png" | tee "$out/browser.log"
grep -q 'GF8.3 PLAYWRIGHT OK' "$out/browser.log"
sha256sum --quiet -c "$out"/{frozen,agents}.sha256 outputs/gf82/{frozen,rows}.sha256
