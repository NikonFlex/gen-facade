# Калибровка свода и допусков на 82 домах train + val

[проверено] 14.12.2026, gf#615. Команды ниже выполнены на разметке ревизии
`a325c2f`. Опись источника manual даёт 146 домов, из них 67 train и 15 val
из stroim. Остальные 64 test (15 stroim, 27 FreeFarmhouse и 22 Solar Decathlon)
участвуют только в контроле после фиксации параметров. Прежний протокол gf#404 и
результаты моделей в той ревизии относятся к калибровке со смешанными частями.

## Повтор

Из корня репозитория в окружении с установленным пакетом. Изолированная опись
нужна, чтобы не перезаписывать рабочие примеры. Источник разбиения для обеих
команд — `manual.split_map` по полному списку путей до фильтрации.
Без `--splits` датчик и свод выбирают train и val.

```sh
export PYTHONPATH="$PWD"
d=tmp/rundo/615
mkdir -p "$d/config"
printf '[paths]\nsamples_dir = "tmp/rundo/615/samples"\n' > "$d/config/data.toml"
genfacade -c "$d/config" manual
python3 tools/tolerance_probe.py --source manual --markup markup --splits train val
genfacade -c "$d/config" guidelines --splits train val -o "$d/train-val.md"
python3 - <<'PY'
from itertools import combinations
from pathlib import Path
from genfacade import config, guidelines
from genfacade.datasets import store
from genfacade.schema import Source
from tools import tolerance_probe as probe

cfg = config.load(Path("tmp/rundo/615/config"))
root = cfg.data.paths.samples_dir
samples = [s for i in store.ids(root, Source.MANUAL)
           if (s := store.read(root, Source.MANUAL, i)).split in store.CALIBRATION_SPLITS]
print(guidelines.calibrate_quantiles(samples, cfg.guidelines.guideline))
measured = probe.measure([s.sheet for s in samples])
for name, values in measured.values.items():
    print(name, probe.percentiles(values, [75, 80, 85, 87, 90, 93]))
pixels = [abs(a.y_m + a.h_m - b.y_m - b.h_m) * cfg.baselines.vectorizer.long_side_px
          / max(f.side.length_m, s.sheet.spec.eaves_m)
          for s in samples for f in s.sheet.facades for row in probe.rows(f)
          for a, b in combinations(row, 2)]
print(probe.percentiles(pixels, [82]))
PY
```

## Выбор допусков

[проверено] Линейные процентили по наблюдениям. Метровые допуски округлены до
шага записи 0,05 м, растровый до пикселя. Для ряда и оси берём границу перед
ростом разброса (у ряда p90 уже 0,197 м, у оси p80 уже 0,193 м). Для отклонений
от линии этажа и растра сохранены уровни процентилей gf#403.

| Параметр | Наблюдений | Процентиль | Замер | Порог |
|---|---:|---:|---:|---:|
| align_m | 212 рядов | 85 | 0,0417 | 0,05 |
| snap_m | 696 окон | 87 | 0,1376 | 0,15 |
| window_jump_m | 696 окон | 93 | 0,2873 | 0,30 |
| axis_tol_m | 46 пар | 75 | 0,0328 | 0,05 |
| align_px | 585 пар | 82 | 2,837 | 3 |

## Границы правил

[проверено] `calibrate_quantiles` отклоняет весь вызов с тестовым домом. Окна
во фронтоне исключены через `storeys`, как при проверке правил. У высоты
подоконника пропущены окна в пол. Для эмпирических min используется p5,
для max и допусков p95, с округлением до сотых.

[проверено] Для `window_vertical_axes` и `facade_symmetry` в gf#640 принят
допуск осей `axis_tol_m` из `metrics.toml` (0,05 м). Он используется и для
зеркальных пар в `metrics/wall_features.py`. Значения p95 ниже описывают
разброс на всех фасадах, включая асимметричные. При таком допуске
смещение окна более чем на три метра считалось бы совпадением.

| Величина | n | p5 | p95 |
|---|---:|---:|---:|
| aspect | 628 | 0.5512 | 2.7834 |
| corner_distance | 628 | 0.5185 | 5.3851 |
| door_head_line | 102 | 0.0000 | 0.5030 |
| door_height | 135 | 1.9766 | 2.5123 |
| door_width | 135 | 0.8585 | 2.0090 |
| floor_height | 94 | 2.0248 | 3.5660 |
| floor_opening_width | 440 | 0.0000 | 0.5873 |
| head_height | 628 | 1.9384 | 2.8215 |
| head_line | 191 | 0.0000 | 0.4726 |
| head_to_eaves | 555 | 0.1893 | 1.2655 |
| opening_share | 380 | 0.0000 | 0.4250 |
| pier_min | 416 | 0.1865 | 3.4761 |
| plinth_height | 82 | 0.1500 | 0.8000 |
| shutter_width | 2 | 0.4699 | 0.4908 |
| sill_height | 524 | 0.1749 | 1.7881 |
| symmetry | 232 | 0.0000 | 3.3050 |
| types_per_house | 82 | 2.0000 | 7.0000 |
| vertical_axes | 34 | 0.0000 | 3.5921 |

Минимум простенка оставлен 0,5 м по Spiekeroog (gf#612). Если p5 зазоров
неположителен, датчик отдельно выводит исходное распределение и p5 положительных
простенков. Дверь проверяется по `min(1,8 м, 0,75 × высота этажа)`, где
0,75 = 1,8 / 2,4 по решению №143. Три формата окон на фасад, 0,15 м для линии
верха и 0,20 м для фриза сохранены по источникам свода. Для ставен двух случаев
недостаточно для новой границы. У четырёх модульных проверок прежние 0,01 м
заменены половиной шага сетки 0,025 м. У Flagg сохранён больший допуск 0,03 м.

## Контроль замороженных порогов

```sh
genfacade -c "$d/config" guidelines --splits test -o "$d/test.md"
python3 tools/tolerance_probe.py --source manual --samples-dir "$d/samples" --splits test
genfacade -c "$d/config" guidelines --splits train val test -o docs/facade-rules.md
```

[проверено] Первые три строки — пары окон, последние три — дома, прошедшие
проверку целиком, из домов с применимым правилом. Все 96 правил с причинами и
источниками приведены в [полном своде](facade-rules.md).

| Проверка | train + val | test |
|---|---:|---:|
| Верх ряда, м | 478/585 | 536/646 |
| Центр оси, м | 36/46 | 80/91 |
| Верх ряда, px | 480/585 | 535/646 |
| window_module_100mm | 9/82 | 3/64 |
| pier_min | 53/82 | 34/61 |
| door_min_height | 82/82 | 64/64 |
