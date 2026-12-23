#!/usr/bin/env bash
# Independent replication with the original code, training data and fitted weights.
set -euo pipefail
cd "$(dirname "$0")/../../.."
export PATH=/root/dev/gen-facade/.venv/bin:$PATH
export GF37_FINAL=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
p=tools/hybrid/gf91
d=outputs/gf91
root=$PWD
check_primary() {
  for list in actions fit-inputs inputs frozen measured; do
    sha256sum --quiet -c "$d/$list.sha256"
  done
}
check_primary
case "${1:-all}" in
  all)
    mkdir "$d/confirm"
    # generate.sh changes to the repo root relative to its own directory.
    sed 's/731000:0 741000:1 751000:2/761000:3 771000:4 781000:5/' "$p/generate.sh" >"$d/confirm/generate.sh"
    bash "$d/confirm/generate.sh" >"$d/confirm/generate.log" 2>&1
    ;;
  gallery)
    cd "$d/confirm"
    sha256sum --quiet -c "$d"/{inputs,frozen,measured}.sha256
    bash "$p/workers.sh" render "$root/$p/render.mjs"
    node "$root/$p/render.mjs" finish
    sed -i -e 's/ИТМО · GF9.1/ИТМО · GF9.1 · Повтор/' \
           -e 's/<title>GF9.1 ·/<title>GF9.1 · Повтор ·/' "$d/gallery/index.html"
    python3 -m tools.hybrid.gf91.portable
    exit 0
    ;;
  compare) ;;
  *) exit 2 ;;
esac
cd "$d/confirm"
mkdir -p "$d"
link_input() {
  if [[ ! -L "$1" ]]; then ln -s "$root/$1" "$1"; fi
  test "$1" -ef "$root/$1"
}
link_input tools
link_input docs
for old in gf825 gf826 gf829 gf830 gf831 gf832 gf833 gf9; do link_input "outputs/$old"; done
for file in train train.json scorer.pt fit.json 731000 741000 751000 761000 771000 781000; do
  link_input "$d/$file"
done
test ! -e "$d/test.json"
# Keep the original panel selector frozen. Change only the input series and exclusions.
mkdir model
ln -s "$root/tools/hybrid/gf825" gf825
sed -e 's/\[731,741,751\]/[761,771,781]/' \
    -e '/const seen=history(outline);/a\ for(const id of [731,741,751])for(const x of series("gf91/"+id+"000",outline))seen.add(x.key);' \
    "$p/panel.mjs" >model/panel.mjs
node model/panel.mjs
bash "$p/workers.sh" describe "$root/$p/data.mjs" test
python3 - <<'PY'
from pathlib import Path
import json

def identities(root):
    records = [json.loads(p.read_text()) for p in (root / "test").glob("*.json")]
    assert len(records) == len(json.loads((root / "test.json").read_text()))
    return {r["base"]["hash"] for r in records}, {r["key"] for r in records}

for previous, current in zip(identities(Path("..")), identities(Path("outputs/gf91")), strict=True):
    assert not previous.intersection(current)
PY
sha256sum "$d"/{scorer.pt,fit.json,test.json} "$d"/test/*.json model/panel.mjs >"$d/inputs.sha256"
python3 -m tools.hybrid.gf91.learn plans
cmp "$d/fixed.json" ../fixed.json
sha256sum "$d"/{order,fixed}.json >"$d/frozen.sha256"
date -u
bash "$p/workers.sh" play "$root/$p/eval.mjs"
(cd "$root"; check_primary)
sha256sum --quiet -c "$d/inputs.sha256" "$d/frozen.sha256"
sha256sum "$d"/{trials,sweep}/*.json >"$d/measured.sha256"
python3 -m tools.hybrid.gf91.report
python3 -m tools.hybrid.gf91.diagnosis >"$d/diagnosis.json"
node "$root/$p/structure.mjs" >"$d/structure.json"
date -u
