#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
export PATH=/root/dev/gen-facade/.venv/bin:$PATH
export GF37_FINAL=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
label=$1
shift
ids=()
for i in 0 1 2; do
  node "$@" "$i" 3 >"outputs/gf91/$label-$i.log" 2>&1 &
  ids+=("$!")
done
rc=0
for pid in "${ids[@]}"; do wait "$pid" || rc=1; done
wc -l outputs/gf91/"$label"-?.log
date -u
exit "$rc"
