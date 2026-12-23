#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
export GF37_FINAL=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
stage=$1
split=$2
pids=()
for i in 0 1 2; do
  args=("$split" "$i" 3)
  if [[ "$stage" == visibility ]]; then args=("$i" 3); fi
  node "tools/hybrid/gf11/$stage.mjs" "${args[@]}" >>"outputs/gf11/$stage-$split-$i.log" 2>&1 &
  pids+=("$!")
done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
wc -l outputs/gf11/"$stage-$split"-?.log
date -u
exit "$rc"
