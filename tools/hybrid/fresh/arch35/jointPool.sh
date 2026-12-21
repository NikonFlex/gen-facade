#!/bin/sh
set -eu
dest=${1:?Нужен новый каталог}
mkdir "$dest"
work() { node tools/hybrid/fresh/arch35/jointRun.mjs "${STUDIO31:-tmp/gf31/site}" "${ATLAS35:-tmp/gf35/site}" "$dest" "$1"; }
work 0/3 &
first=$!
work 1/3 &
second=$!
work 2/3
wait "$first"
wait "$second"
