#!/bin/sh
set -eu
node "$@" 0/3 &
first=$!
node "$@" 1/3 &
second=$!
node "$@" 2/3 &
third=$!
status=0
for worker in "$first" "$second" "$third"; do
 wait "$worker" || status=1
done
[ "$status" = 0 ] && node "$@" finish
