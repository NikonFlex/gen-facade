#!/bin/sh
set -eu
dest=${1:?Нужен новый каталог}
export GF37_FINAL=1
sh tools/hybrid/fresh/arch37/run.sh "$dest" "${2:-391000}" "${3:-0}"
python3 -m tools.hybrid.fresh.arch37.strict "$dest/site" "$dest/strict"
cp "$dest/strict/strict.zip" "$dest/site/"
