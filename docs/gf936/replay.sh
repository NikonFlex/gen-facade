#!/bin/sh
# Из корня репозитория после подготовки DEV82.
set -eu
root=$(pwd)
dest=${1:?Нужен новый каталог опыта}
export PYTHONPATH="$root:$root/docs/gf934"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
cmp docs/data/dev82-v2.csv outputs/dev82-replay/_results.csv
python3 docs/gf936/scope.py "$dest"
python3 docs/gf936/families.py > "$dest/families.csv"
cmp docs/gf936/families.csv "$dest/families.csv"
cmp docs/gf936/windows.csv "$dest/windows.csv"
cd "$dest"
for seed in 934 935 936; do
    python3 "$root/docs/gf934/refit.py" "$seed"
    python3 "$root/docs/gf934/rerun.py" "$seed" > "outputs/gf934/v2-$seed/violations.jsonl"
done
python3 "$root/docs/gf936/score.py"
python3 "$root/docs/gf936/quality.py"
cat outputs/gf934/wall-summary.csv
mkdir -p guarded/outputs
cd guarded
ln -s ../docs docs
ln -s ../../outputs/dev82-replay outputs/dev82-replay
for seed in 934 935 936; do
    python3 "$root/docs/gf936/guarded.py" "$seed" .. > "$seed.jsonl"
    mv "$seed.jsonl" "outputs/gf934/v2-$seed/violations.jsonl"
done
python3 "$root/docs/gf936/score.py"
python3 "$root/docs/gf936/quality.py"
cat outputs/gf934/wall-summary.csv
