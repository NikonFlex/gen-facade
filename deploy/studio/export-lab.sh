#!/usr/bin/env bash
# Запуск из корня репозитория. Только данные для просмотра, без весов и сырых архивов.
set -euo pipefail
find data/samples/{synthetic,buildingnet,manual} data/stroim -mindepth 1 -maxdepth 2 -type f \
    \( -path 'data/samples/*/*.json' -o -path 'data/stroim/*/facade*.jpg' -o -path 'data/stroim/*/plan*.jpg' \) \
    -print0 | tar --null -T - -czf - \
        tmp/gpu-results-step1/{data/train.jsonl,eval/summary.md,loss.json} \
        tmp/gpu-results-step1-v3/loss.json \
        tmp/gpu-results-step1-v3-full/step1-lora-49168574303/{summary.md,loss.json} \
        tmp/gpu-results-ref-eval*/ref-eval-*/reference_summary.md tmp/gf648/model/loss.json
