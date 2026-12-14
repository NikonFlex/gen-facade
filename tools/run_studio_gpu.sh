#!/usr/bin/env bash
# Запуск GenFacade Studio + Lab на локальной GPU (RTX 3060 12 ГБ) с обеими моделями:
#   1) Step 1 QLoRA v3 (текст -> параметры и правки дома, ~2.8 ГБ VRAM)
#   2) Qwen2.5-VL-3B-Instruct (фото-референс -> стиль и палитра, ~3.4 ГБ VRAM)
# Итого ~6.2 ГБ VRAM из 12 ГБ — обе модели живут в памяти одновременно.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-/home/runner/venvs/genfacade/bin/python}"
if [ ! -x "$PYTHON" ]; then
  PYTHON="$ROOT/.venv/bin/python"
fi

ADAPTER="${GENFACADE_STEP1_ADAPTER:-}"
if [ -z "$ADAPTER" ]; then
  for cand in \
    "/home/runner/models/step1-latest/adapter" \
    "$ROOT/data/models/step1-lora-v3" \
    "$ROOT/tmp/gpu-results-step1-v3-full/step1-lora-49168574303/adapter"
  do
    if [ -d "$cand" ]; then
      ADAPTER="$cand"
      break
    fi
  done
fi

if [ -z "$ADAPTER" ]; then
  echo "WARNING: Step 1 LoRA adapter not found; Step 1 will run in CPU stub fallback." >&2
else
  echo "Step 1 QLoRA adapter: $ADAPTER"
fi

VLM="${GENFACADE_REF_VLM:-Qwen/Qwen2.5-VL-3B-Instruct}"
PORT="${PORT:-8014}"
HOST="${HOST:-0.0.0.0}"

export GENFACADE_STEP1_ADAPTER="$ADAPTER"
export GENFACADE_REF_VLM="$VLM"
export PYTORCH_CUDA_ALLOC_CONF="${PYTORCH_CUDA_ALLOC_CONF:-expandable_segments:True}"

if ! "$PYTHON" -c "import fastapi, uvicorn" >/dev/null 2>&1; then
  echo "Installing [viewer] dependencies into venv..."
  "$(dirname "$PYTHON")/pip" install -q --no-build-isolation -e ".[viewer]"
fi

echo "Reference VLM:        $GENFACADE_REF_VLM"
echo "Starting GenFacade Studio + Lab on http://${HOST}:${PORT}/ (Lab: /lab)"
exec "$PYTHON" -m genfacade.cli serve --studio --host "$HOST" --port "$PORT"
