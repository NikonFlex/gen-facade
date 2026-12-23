#!/usr/bin/env bash
# Run in a separate worktree with the prior source projects and Studio 3.7.
set -euo pipefail
cd "$(dirname "$0")/../../.."
export PATH=/root/dev/gen-facade/.venv/bin:$PATH
export GF37_FINAL=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
p=tools/hybrid/gf9
d=outputs/gf9

workers(){
  local name=$1
  shift
  local pids=() rc=0
  for i in 0 1 2; do
    node "$@" "$i" 3 >"$d/$name-$i.log" 2>&1 &
    pids+=("$!")
  done
  for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
  return "$rc"
}

case "${1:-all}" in
  all)
    test ! -e "$d"
    mkdir -p "$d"
    bash "$p/generate.sh"
    node "$p/panel.mjs" train
    node "$p/panel.mjs" test
    workers train "$p/data.mjs" train
    workers describe "$p/data.mjs" test
    ;;
  compare)
    test ! -e "$d/decoder.pt"
    test ! -e "$d/trials"
    ;;
  *) exit 2 ;;
esac
test "$(find "$d/train" -name '*.json' | wc -l)" = 96
test "$(find "$d/test" -name '*.json' | wc -l)" = 100
sha256sum "$d"/{train,test}.json "$d"/{train,test}/*.json "$p"/*.{mjs,py} docs/hybrid/gf9/protocol.md >"$d/inputs.sha256"
python3 -m tools.hybrid.gf9.learn
sha256sum "$d"/{decoder.pt,fit.json,order.json} >"$d/frozen.sha256"
date -u
workers play "$p/play.mjs"
sha256sum --quiet -c "$d/inputs.sha256"
sha256sum --quiet -c "$d/frozen.sha256"
sha256sum "$d"/trials/*.json >"$d/trials.sha256"
python3 -m tools.hybrid.gf9.results
date -u
python3 -m tools.hybrid.gf9.fixed plan
sha256sum "$d/fixed-order.json" "$p"/fixed.{py,mjs} docs/hybrid/gf9/control.md >"$d/fixed.sha256"
workers fixed "$p/fixed.mjs"
sha256sum --quiet -c "$d/fixed.sha256"
python3 -m tools.hybrid.gf9.fixed report
workers render "$p/render.mjs"
node "$p/render.mjs" finish
date -u
node "$p/panel.mjs" reserve
workers describe-reserve "$p/data.mjs" reserve
python3 -m tools.hybrid.gf9.reserve plan
sha256sum "$d"/{reserve-order.json,decoder.pt,fixed-order.json} "$p"/{play.mjs,learn.py,reserve.py,policy.py,results.py} docs/hybrid/gf9/confirmation.md >"$d/reserve.sha256"
for i in 0 1 2; do
  node "$p/play.mjs" "$i" 3 reserve >"$d/reserve-$i.log" 2>&1 &
  ids[$i]=$!
done
for pid in "${ids[@]}"; do wait "$pid"; done
sha256sum --quiet -c "$d/reserve.sha256"
python3 -m tools.hybrid.gf9.reserve report
