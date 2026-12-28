#!/bin/sh
# Из корня репозитория. Архив v1 содержит только ранее открытые результаты.
set -eu
archive_root=${1:?Нужен путь к data/metrics/final}
browser_python=${2:-python3}
export PYTHONPATH=.
here=docs/gf934
out=outputs/gf934
mkdir -p "$out/preview" "$out/AB" "$out/CD"
if [ ! -e outputs/dev82-replay ]; then
    python3 -m tools.dev_targets outputs/dev82-replay
fi
cmp outputs/dev82-replay/_results.csv docs/data/dev82-v2.csv
python3 -c 'from tools.final_eval.freeze import verify; import sys, pathlib; print(verify(pathlib.Path(sys.argv[1]))["revision"])' "$archive_root"
python3 "$here/archive.py" "$archive_root"
python3 "$here/sensitivity.py" "$archive_root"
python3 "$here/forms.py" "$archive_root"
python3 "$here/bridge.py"
python3 "$here/probe.py"
python3 "$here/geometry.py"
for sheet in "$here"/results/*.csv; do
    cmp "$sheet" "$out/$(basename "$sheet")"
done
"$browser_python" "$here/style_panel.py"
python3 "$here/view.py"
python3 "$here/tally.py" AB "$out/AB"
python3 "$here/tally.py" CD "$out/CD"
