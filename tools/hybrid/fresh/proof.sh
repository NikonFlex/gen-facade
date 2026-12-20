#!/bin/sh
set -eu
export PYTHONPATH=.
python -m tools.hybrid.fresh.proof
d=tmp/hybrid/fresh
(cd "$d/sheets" && SOURCE_DATE_EPOCH=1797724800 rsvg-convert --format=pdf --output=facades.pdf lev2.svg lev3.svg)
"$d/venv/bin/python" -m tools.hybrid.fresh.proof_check
