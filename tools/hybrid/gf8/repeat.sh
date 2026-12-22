#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
cd "$ROOT"

export PATH="/root/dev/gen-facade/.venv/bin:$PATH"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1

OUT_DIR="outputs/gf8"
HOUSES_DIR="outputs/gf7/series471/source/houses"
BROWSER_TEST="tests/gf8gallery_browser.py"

if [[ -e "$OUT_DIR" ]]; then
  echo "Отказ: каталог $OUT_DIR уже существует. Запускайте повтор в новом рабочем дереве, чтобы не перезаписать результаты." >&2
  exit 1
fi

for doc in docs/hybrid/gf8/plan.md docs/hybrid/gf8/catalogue.md docs/hybrid/gf8/diagnostics.md; do
  if [[ ! -f "$doc" ]]; then
    echo "Не найден обязательный протокол: $doc" >&2
    exit 1
  fi
done

for script in \
  tools/hybrid/gf8/actions.mjs \
  tools/hybrid/gf8/engine.mjs \
  tools/hybrid/gf8/scan.mjs \
  tools/hybrid/gf8/stats.mjs \
  tools/hybrid/gf8/pairs.mjs \
  tools/hybrid/gf8/accent.mjs \
  tools/hybrid/gf8/replacement.mjs \
  tools/hybrid/gf8/pixels.mjs \
  tools/hybrid/gf8/gallery/build.mjs; do
  if [[ ! -f "$script" ]]; then
    echo "Не найден обязательный скрипт: $script" >&2
    exit 1
  fi
done

if [[ ! -f "$BROWSER_TEST" ]]; then
  echo "Не найден браузерный тест: $BROWSER_TEST" >&2
  exit 1
fi

if [[ ! -x /usr/bin/python3 ]]; then
  echo "Не найден /usr/bin/python3" >&2
  exit 1
fi

SOURCE_FILES=()
for i in $(seq -w 1 48); do
  for name in project card observed audit plan; do
    f="$HOUSES_DIR/h$i/$name.json"
    if [[ ! -f "$f" ]]; then
      echo "Не найден исходный файл дома: $f" >&2
      exit 1
    fi
    SOURCE_FILES+=("$f")
  done
done

mkdir -p "$OUT_DIR"
FROZEN_SHA="$OUT_DIR/frozen.sha256"

sha256sum \
  docs/hybrid/gf8/plan.md \
  docs/hybrid/gf8/catalogue.md \
  docs/hybrid/gf8/diagnostics.md \
  tools/hybrid/gf8/*.mjs \
  tools/hybrid/gf8/gallery/* \
  "$BROWSER_TEST" \
  "${SOURCE_FILES[@]}" \
  > "$FROZEN_SHA"

sha256sum --quiet -c "$FROZEN_SHA"

pids=()
for n in 1 2 3; do
  shard=()
  for i in $(seq "$n" 3 48); do
    shard+=("$(printf 'h%02d' "$i")")
  done
  node tools/hybrid/gf8/scan.mjs "${shard[@]}" >"$OUT_DIR/worker$n.log" 2>&1 &
  pids+=("$!")
done

status=0
for pid in "${pids[@]}"; do
  wait "$pid" || status=1
done
if [[ "$status" -ne 0 ]]; then
  echo "Ошибка в одном из параллельных шардов scan.mjs (см. $OUT_DIR/worker*.log)" >&2
  exit 1
fi

sha256sum "$OUT_DIR"/rows/h*.json > "$OUT_DIR/rows.sha256"
node tools/hybrid/gf8/stats.mjs
node tools/hybrid/gf8/pairs.mjs
node tools/hybrid/gf8/accent.mjs
node tools/hybrid/gf8/replacement.mjs
node tools/hybrid/gf8/pixels.mjs
node tools/hybrid/gf8/gallery/build.mjs
test -s "$OUT_DIR/web/data.json"
/usr/bin/python3 "$BROWSER_TEST" | tee "$OUT_DIR/browser.log"
if ! grep -Fq "GF8 PLAYWRIGHT OK" "$OUT_DIR/browser.log"; then
  echo "Браузерный тест не подтвердил маркер GF8 PLAYWRIGHT OK (возможен пропуск)." >&2
  exit 1
fi

sha256sum --quiet -c "$FROZEN_SHA"
echo "GF8 catalogue repeat finished cleanly."
