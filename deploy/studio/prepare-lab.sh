#!/usr/bin/env bash
# Работает в отдельной директории свежего снимка до подключения к приложению.
set -euo pipefail
cd "${1:?snapshot directory}"
test -s tmp/gpu-results-step1/data/train.jsonl
for folder in tmp/gpu-results-ref-eval*/ref-eval-*; do
    id=${folder##*-}
    [[ "$id" =~ ^[0-9]+$ ]]
    install -Dm644 "$folder/reference_summary.md" "tmp/ref_$id/reference_summary.md"
done
for file in summary.md loss.json; do
    install -Dm644 tmp/gpu-results-step1-v3-full/step1-lora-*/"$file" "tmp/gpu-results-step1-v3-full/$file"
done
install -Dm644 tmp/gf648/model/loss.json tmp/gpu-results-step1-edit-49428879591/loss.json
chmod -R a+rX data tmp
