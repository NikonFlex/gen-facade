#!/usr/bin/env bash
# Запуск из корня репозитория. Только данные для просмотра, без весов и сырых архивов.
set -euo pipefail
# Рекурсивный обход data/metrics включает и e2e/<id>/06_sheet.json.
extra=()
for folder in data/resplan/houses data/metrics; do
    if [[ -d "$folder" ]]; then extra+=("$folder"); fi
done
{
    find data/samples/{synthetic,buildingnet,manual} data/stroim -mindepth 1 -maxdepth 2 -type f \
        \( -path 'data/samples/*/*.json' -o -path 'data/stroim/*/facade*.jpg' -o -path 'data/stroim/*/plan*.jpg' \) \
        -print0
    if (( ${#extra[@]} )); then
        find "${extra[@]}" -type f \
            \( -name '*.json' -o -name '*.svg' -o -name '*.png' -o -path 'data/metrics/frontier/*.bin' \) -print0
    fi
} | tar --null -T - -czf - \
        tmp/gpu-results-step1/{data/train.jsonl,eval/summary.md,loss.json} \
        tmp/gpu-results-step1-v3/loss.json \
        tmp/gpu-results-step1-v3-full/step1-lora-49168574303/{summary.md,loss.json} \
        tmp/gpu-results-ref-eval*/ref-eval-*/reference_summary.md tmp/gf648/model/loss.json
