#!/bin/sh
set -eu
dest=${1:?Нужен новый каталог}
src=tools/hybrid/fresh/arch35
studio=${STUDIO31:-tmp/gf31/site}
prev=${ATLAS34:-tmp/gf34/atlas/site}
start=${2:-}
mkdir "$dest"
work() { node "$src/pool.mjs" "$studio" "$prev" "$dest" "$1" "$start"; }
work 0/3 &
first=$!
work 1/3 &
second=$!
work 2/3
wait "$first"
wait "$second"
work finish
