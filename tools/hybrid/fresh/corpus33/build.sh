#!/bin/sh
# Из корня репозитория в новый каталог. Python проекта и Python с Chromium могут отличаться.
set -eu
out=${1:?Укажите новый каталог корпуса}
src=tools/hybrid/fresh/corpus33
settings=${2:-$src/sample.json}
site=${STUDIO31:-tmp/gf31/site}
wave=${WAVE32:-tmp/gf32/wave/new}
browser=${BROWSER_PYTHON:-python3}
mkdir "$out"
mkdir "$out/pool"
node "$src/pool.mjs" "$site" "$settings" "$out/pool" 0/3 &
first=$!
node "$src/pool.mjs" "$site" "$settings" "$out/pool" 1/3 &
second=$!
node "$src/pool.mjs" "$site" "$settings" "$out/pool" 2/3
wait "$first"
wait "$second"
node "$src/choose.mjs" "$site" "$wave" "$out" "$settings"
cp "$src"/gallery/* "$out/site/"
node "$src/replay.mjs" "$site" "$out"
"$browser" "$src/shoot.py" "$out/site"
python3 -m tools.hybrid.fresh.corpus33.release "$out/site"
