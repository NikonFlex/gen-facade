#!/usr/bin/env bash
# Ручной показ на home-3060. Приватный ключ остаётся в WSL.
set -euo pipefail
umask 077
state="$HOME/.local/share/genfacade-demo"
mkdir -p "$state"
case "${1:-}" in
  prepare)
    if [[ ! -f "$state/id" ]]; then
      ssh-keygen -q -t ed25519 -N '' -C studio -f "$state/id"
    fi
    cat "$state/id.pub"
    df -h "$HOME"
    if [[ -S "/run/user/$(id -u)/bus" ]]; then echo "user bus available"; fi
    python3 -m venv "$state/venv"
    "$state/venv/bin/pip" install -q "$TORCH" "$TORCHVISION" --index-url "$TORCH_INDEX"
    "$state/venv/bin/pip" install -q '.[viewer,models-cuda]'
    "$state/venv/bin/python" tools/download_models.py --root "$state"
    bash tools/home_pdf.sh
    ;;
  serve)
    : "${STUDIO_HOST:?}" "${STUDIO_HOST_KEY:?}"
    printf '%s %s\n' "$STUDIO_HOST" "$STUDIO_HOST_KEY" > "$state/known_hosts"
    if [[ -s model/layout/model.pt ]]; then
      mkdir -p "$state/data/models/layout"
      if [[ -s "$state/data/models/layout/model.pt" && ! -s "$state/data/models/layout/model.pt.v1.bak" ]]; then
        cp -p "$state/data/models/layout/model.pt" "$state/data/models/layout/model.pt.v1.bak"
      fi
      cp -f model/layout/model.pt "$state/data/models/layout/model.pt"
      echo "Installed updated layout model.pt ($(stat -c%s "$state/data/models/layout/model.pt") bytes)"
    fi
    # Отдельный checkout исходников, на которых прошёл экзамен модели.
    cp tools/studio_worker.py validated/tools/
    cp genfacade/models/bridge.py validated/genfacade/models/
    cd validated
    mkdir -p data
    ln -sT "$state/data/models" data/models
    export PYTHON="$state/venv/bin/python" HOST=127.0.0.1 PORT=8014
    export GENFACADE_STEP1_ADAPTER="$PWD/data/models/step1-lora-v3"
    export GENFACADE_STEP1_LABEL=qlora-v3
    if [[ "${EDIT_RUN:-0}" != 0 ]]; then
      [[ "$EDIT_RUN" =~ ^[0-9]+$ ]] || exit 2
      export GENFACADE_STEP1_ADAPTER="$state/edit-$EDIT_RUN/adapter"
      export GENFACADE_STEP1_LABEL="qlora-edit-$EDIT_RUN"
      test -s "$GENFACADE_STEP1_ADAPTER/adapter_model.safetensors"
    fi
    export PYTHONPATH="$PWD"
    export GENFACADE_REF_VLM=Qwen/Qwen2.5-VL-3B-Instruct
    export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
    if [[ "${GENFACADE_QWEN_ONLY:-0}" == 1 ]]; then
      "$PYTHON" -m tools.native_studio verify 0 "$EDIT_RUN"

    fi
    out=$(mktemp -d)
    "$PYTHON" -m genfacade.cli run tests/fixtures/simple_house.svg -t "Двухэтажный дом" -o "$out/check"
    "$PYTHON" - "$out/check/meta.json" <<'PY'
import json
import os
import sys
from pathlib import Path

meta = json.loads(Path(sys.argv[1]).read_text())
print(meta["step1_model"], meta["step1_fallback"], meta["layout"]["model"])
assert meta["step1_model"] == os.environ["GENFACADE_STEP1_LABEL"]
assert meta["step1_fallback"] is False
assert meta["layout"]["model"].endswith("data/models/layout/model.pt")
PY
    "$PYTHON" -m uvicorn tools.studio_worker:create --factory --host "$HOST" --port "$PORT" > "$state/studio.log" 2>&1 &
    app=$!
    trap 'kill "$app" 2>/dev/null || true' EXIT
    curl -fsS --retry 30 --retry-connrefused --retry-delay 2 "http://$HOST:$PORT/status"
    while kill -0 "$app" 2>/dev/null; do
      ssh -NT -i "$state/id" -o IdentitiesOnly=yes -o BatchMode=yes \
        -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$state/known_hosts" \
        -o ExitOnForwardFailure=yes -o ServerAliveInterval=20 -o ServerAliveCountMax=3 \
        -R "127.0.0.1:18014:$HOST:$PORT" "facade@$STUDIO_HOST" || sleep 10
    done
    exit 1
    ;;
  *) exit 2 ;;
esac
