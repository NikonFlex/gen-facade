#!/usr/bin/env bash
set -euo pipefail

if [[ -e outputs/gf7 ]]; then
  echo "outputs/gf7 already exists; refusing to rerun into existing directory" >&2
  exit 1
fi

mkdir -p outputs/gf7/rows outputs/gf7/transfer/rows outputs/gf7/fine/rows

sed 's@gf6/series461@gf7/series471@g;s/461000/471000/g' tools/hybrid/gf6/houses.sh | sh

python3 -m tools.hybrid.gf7.prepare

sha256sum \
  docs/hybrid/gf7/{protocol.md,requests.tsv} \
  tools/hybrid/gf7/{engine.mjs,run.py} \
  tools/hybrid/gf6/{engine.mjs,primitives.mjs,qwen.py} \
  tools/hybrid/gf5/{geometry,inspect,measure}.mjs \
  outputs/gf7/series471/source/houses/h{01..12}/{project,card,observed,audit,plan}.json \
  > outputs/gf7/inputs.sha256

sha256sum \
  tools/hybrid/gf7/{policy,prepare}.py \
  outputs/gf7/{jobs,gold}.json \
  > outputs/gf7/policy.sha256

sha256sum \
  tools/hybrid/gf7/{report,transfer,fine_report,brief,pack}.py \
  tools/hybrid/gf7/fine.mjs \
  > outputs/gf7/aggregation.sha256

for h in h{01..12}; do
  node tools/hybrid/gf7/engine.mjs \
    "outputs/gf7/series471/source/houses/${h}" \
    "outputs/gf7/rows/${h}.json"
done

sha256sum outputs/gf7/rows/*.json > outputs/gf7/rows.sha256

sha256sum -c outputs/gf7/inputs.sha256
sha256sum -c outputs/gf7/policy.sha256
sha256sum -c outputs/gf7/aggregation.sha256
sha256sum -c outputs/gf7/rows.sha256

python3 -u -m tools.hybrid.gf7.run
python3 -m tools.hybrid.gf7.report
node tools/hybrid/gf7/gallery/build.mjs

for h in h{13..48}; do
  node tools/hybrid/gf7/engine.mjs \
    "outputs/gf7/series471/source/houses/${h}" \
    "outputs/gf7/transfer/rows/${h}.json"
done

sha256sum outputs/gf7/transfer/rows/*.json > outputs/gf7/transfer-rows.sha256

for h in h{01..48}; do
  node tools/hybrid/gf7/fine.mjs \
    "outputs/gf7/series471/source/houses/${h}" \
    "outputs/gf7/fine/rows/${h}.json"
done

sha256sum outputs/gf7/fine/rows/*.json > outputs/gf7/fine-rows.sha256

python3 -m tools.hybrid.gf7.transfer
python3 -m tools.hybrid.gf7.fine_report
node tools/hybrid/gf7/gallery/build.mjs --out outputs/gf7/web/transfer
node tools/hybrid/gf7/gallery/build.mjs --out outputs/gf7/web/fine

python3 -m tools.hybrid.gf7.brief
/usr/bin/python3 -c '
from pathlib import Path
from playwright.sync_api import sync_playwright
src = Path("outputs/gf7/web/brief.html").resolve()
dst = Path("outputs/gf7/web/brief.pdf").resolve()
with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)
    page = browser.new_page()
    page.set_content(src.read_text(encoding="utf-8"))
    page.emulate_media(media="print")
    page.pdf(path=str(dst), prefer_css_page_size=True, print_background=True)
    browser.close()
'
python3 -m tools.hybrid.gf7.pack

sha256sum -c outputs/gf7/inputs.sha256
sha256sum -c outputs/gf7/policy.sha256
sha256sum -c outputs/gf7/aggregation.sha256
sha256sum -c outputs/gf7/rows.sha256
sha256sum -c outputs/gf7/transfer-rows.sha256
sha256sum -c outputs/gf7/fine-rows.sha256
