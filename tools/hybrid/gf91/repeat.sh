#!/usr/bin/env bash
# Stage "compare" starts from the complete descriptions and the frozen model.
set -euo pipefail
cd "$(dirname "$0")/../../.."
export PATH=/root/dev/gen-facade/.venv/bin:$PATH
export GF37_FINAL=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
p=tools/hybrid/gf91
d=outputs/gf91
case "${1:-all}" in
  all)
    mkdir "$d"
    cp outputs/gf9/train.json "$d/train.json"
    sha256sum "$p"/{data,groups}.mjs tools/hybrid/gf9/engine.mjs "$d/train.json" >"$d/actions.sha256"
    bash "$p/workers.sh" train "$p/data.mjs" train
    sha256sum --quiet -c "$d/actions.sha256"
    sha256sum "$d"/train/*.json "$p"/{learn,orders}.py docs/hybrid/gf91/protocol.md >"$d/fit-inputs.sha256"
    python3 -m tools.hybrid.gf91.learn train >"$d/fit.log" 2>&1
    bash "$p/generate.sh"
    node "$p/panel.mjs"
    bash "$p/workers.sh" describe "$p/data.mjs" test
    ;;
  compare)
    test ! -e "$d/order.json"
    test ! -e "$d/trials"
    ;;
  *) exit 2 ;;
esac
sha256sum --quiet -c "$d/actions.sha256"
sha256sum --quiet -c "$d/fit-inputs.sha256"
sha256sum "$d"/{scorer.pt,fit.json,test.json} "$d"/test/*.json outputs/gf9/fixed-order.json \
  "$p"/{eval,panel}.mjs "$p"/report.py tools/hybrid/gf9/{results.py,policy.py,play.mjs} >"$d/inputs.sha256"
python3 -m tools.hybrid.gf91.learn plans
sha256sum "$d"/{order,fixed}.json >"$d/frozen.sha256"
date -u
bash "$p/workers.sh" play "$p/eval.mjs"
for name in actions fit-inputs inputs frozen; do
  sha256sum --quiet -c "$d/$name.sha256"
done
sha256sum "$d"/{trials,sweep}/*.json >"$d/measured.sha256"
python3 -m tools.hybrid.gf91.report
date -u
bash "$p/workers.sh" render "$p/render.mjs"
node "$p/render.mjs" finish
python3 -m tools.hybrid.gf91.portable
date -u
