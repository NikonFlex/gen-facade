# gf#862 · Блок 4: Гибридный русский парсер и избирательный `User Override`

Статус: **ПРОЕКТ / ПРОТОКОЛ (до запуска обучения и прогонов)**  
Зона: `tools/hybrid/gf862/parser/`, `tests/test_gf862_parser*.py`, `outputs/gf862/parser/`, `docs/hybrid/gf862/parser.md`.

## 1. Цель эксперимента

Проверить на независимом замороженном стресс-наборе из **100 сложных русских фраз** (`outputs/gf862/parser/stress_ru100.json`), превосходит ли связка **типизированных правил + компактного нейросетевого связывания с комнатами/стенами (`HybridBinder`)** чистую компактную нейросеть (`PureNeuralParser`) по структуре, привязке целей, точности чисел/единиц и честным отказам, а также проверить **избирательность `User Override`** на контрольных парах по трём типам (`round_window`, `full_span_glazing`, `texture_spacing`).

## 2. Изоляция и раздельные шаблоны

- Данные `/root/dev/gen-facade/data/` в Блоке 4 **не читаются**.
- Синтетический корпус обучения/валидации (`parser_data.py`) строится из собственного пула шаблонов (`DATA_SEED = 862411`, `VAL_SEED = 862412`), строго не пересекающегося со строками и составными шаблонами `stress_ru100.json` (проверяется автотестом).
- **100 фраз стресс-набора** (5 равных групп по 20 фраз):
  1. `numeric_units` — числа (десятичные через `,` и `.`, диапазоны, русские числительные), единицы (`мм`, `см`, `м`, `лк`, `точки/лучи`).
  2. `exception_scope` — отрицания с областью исключения (`«без <X>, кроме <Y>»`, `«никаких <X>, но для <Y> оставить»`).
  3. `multi_clause_links` — многочастные запросы с адресацией конкретных комнат и сторон света/стен к графу кандидатов.
  4. `refusals_conflicts` — физически невыполнимые габариты/параметры и прямые логические противоречия.
  5. `override_pairs` — 20 запросов по 3 типам `User Override` (`round_window`, `full_span_glazing`, `texture_spacing`).

## 3. Сравниваемые методы и гиперпараметры (1 поток CPU)

Все прогоны строго на `/root/dev/gen-facade/.venv/bin/python3`, `OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, `torch.set_num_threads(1)`.

| Метод | Архитектура | Параметры | Обучение / бюджет | Seed |
|---|---|---|---|---|
| `PureNeuralParser` | Hashed char 3–5 n-gram (2048) + BiGRU (hidden 32) + multi-label structure/refusal heads + numeric regression head + dot-product node scorer | ~200–300K | `train≈1200`, `val≈240`, `AdamW(lr=3e-3, wd=1e-2)`, `batch=64`, `epochs=14`, CosineLR | `862401` |
| `HybridBinder` | Типизированные правила (`rules.py`: числа, мм/см/м, исключения, противоречия, физические пределы) + компактный нейросетевой скорер связей `(clause char n-gram + node features)` | ~80–150K | `train≈1200`, `val≈240`, `AdamW(lr=3e-3, wd=1e-2)`, `batch=64`, `epochs=14`, CosineLR | `862402` |

## 4. Метрики и критерии

- `structure_exact`: доля фраз с точным совпадением всего набора бинарных признаков структуры (`has_forbid`, `has_except`, `has_round`, `has_full_span`, `has_spacing`, `has_conflict`, `has_impossible`, `refusal`).
- `links_f1`: микро/макро F1 привязки клауз к целевым узлам комнат/стен графа (`RoomNode`).
- `numeric_exact_tol`: доля верного извлечения числовых ограничений с допуском `±0.01 м` / `±1 мм` / `±1 лк` / `±1 луч`.
- `refusal_f1`: F1 распознавания физически невыполнимых размеров и противоречий (`IMPOSSIBLE_SIZE`, `CONFLICTING_CLAUSE`).
- `override_pair_pass`: для всех 3 типов (`ROUND_WINDOW`, `FULL_SPAN_GLAZING`, `TEXTURE_SPACING`) на контрольных парах проверяются одновременно:
  1. `User Override` обнуляет **только целевой локальный мягкий стилевой штраф** на целевом элементе;
  2. посторонний стилевой штраф (например, нарушение ритма или другой проём) **остаётся ненулевым**;
  3. независимый физический запрет (коллизия, выход за стену, зазор `< 0.45 м`, шаг вне `[15, 600] мм`) **не обходится** флагом `User Override`.
- `latency_ms_per_phrase`: средняя задержка на 1 потоке CPU.

## 5. Заморозка данных и кода (до запуска обучения)

Файл контрольных сумм: `outputs/gf862/parser/freeze.sha256` (обновлён **2026-12-24 12:39 UTC**, до получения любых результатов — техническое исправление: переход с `batch_size=1` на заявленный в §3 `batch_size=64` и фикс `smooth_l1_loss` broadcasting, симметрично для обеих ветвей):
- `stress_ru100.json`: `171ee4662d5e193e2cc29627f9cfe2729778784f1d2792544e9b061960230e58` (заморожен ДО написания `rules.py`)
- `tools/hybrid/gf862/parser/__init__.py`: `8662bf5625882a0f6fd4f1634daeedb248c09e208a50a7715c31af756a062c24`
- `tools/hybrid/gf862/parser/schema.py`: `7620601958fc164c3bc0fe3bafd5854d55fd423cd176c4d42c8f20379ee161ac`
- `tools/hybrid/gf862/parser/rules.py`: `776bb8ad4184bc60b41be24225823fd00a9a5c03d22061c45e61d0af193de4c4`
- `tools/hybrid/gf862/parser/parser_data.py`: `074c76b2243b8327dc5f8357b2823962ca78bb25d60b452f0103d60e835437c2`
- `tools/hybrid/gf862/parser/models.py`: `9a0645ad8438ceb5bd3e62b5e18dd649ae84a8e6aa77d6ee36bd16c135f9444f`
- `tools/hybrid/gf862/parser/override.py`: `90c74d2957947317e28e974c845151e6d5c5e999e9e77a566eca727de6a543a8`
- `tools/hybrid/gf862/parser/eval.py`: `5a6d0030e0efbf64be842839a07537e1de271d9b5af35d7778155ff46cc4ba52`

## 6. Артефакты и инструкция внешнего пересчёта

- `outputs/gf862/parser/stress_ru100.json` + `stress_ru100.sha256` (заморожено до обучения).
- `outputs/gf862/parser/raw.json` — все показы/предсказания обеих моделей, разбор чисел, связей, отказов и парных тестов `override`.
- `outputs/gf862/parser/summary.json` — агрегированные метрики, SHA данных и кода, seed, параметры, время.
- `outputs/gf862/parser/best.svg` и `outputs/gf862/parser/failures.svg` — наглядные векторные карточки удачных разборов и ошибок.
- Инструкция воспроизведения:
  ```bash
  export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
  /root/dev/gen-facade/.venv/bin/python3 -m tools.hybrid.gf862.parser.eval \
    --stress outputs/gf862/parser/stress_ru100.json \
    --out outputs/gf862/parser --epochs 14
  ```

## 7. Результаты замороженного прогона (`stress_ru100.json`, `N=100`, 1 поток CPU)

| Метрика | `PureNeuralParser` (`158 433` params) | `HybridBinder` (`103 729` params) |
|---|---:|---:|
| `structure_exact` (8 флагов) | `0.38` | **`0.97`** |
| `numeric_exact_tol` (`59` фраз с числами) | `0.0169` | **`0.8475`** |
| `refusal_f1` | `0.32` | **`0.9474`** |
| `refusal_code_exact` | `0.79` | **`0.98`** |
| `links_f1` (адресация комнат/стен) | **`0.5727`** | `0.1364` |
| `links_exact` | **`0.46`** | `0.09` |
| `exception_exact` (`20` исключений, с учётом линка) | `0.00` | `0.05` |
| `all_exact` (флаги + связи + числа + отказ) | `0.05` | `0.05` |
| `override_pair_pass` (все 3 типа) | — | **`True` (3/3)** |
| `latency_ms_per_phrase` | `15.285 мс` | **`2.415 мс`** |

### Честные выводы (без подгонки задним числом)
- **Подтверждено:** типизированные правила резко превосходят чистую компактную нейросеть по структуре (`0.97 vs 0.38`), числам/единицам (`0.8475 vs 0.0169`), отказам/конфликтам (`0.9474 vs 0.32`, код `0.98 vs 0.79`) и скорости (`6.3×` быстрее).
- **Подтверждён `User Override` (3/3 типа: `round_window`, `full_span_glazing`, `texture_spacing`):** снимается **ровно** целевой мягкий стилевой штраф (`3.7→1.2`, `4.4→1.4`, `3.3→1.1`), посторонний штраф `other_rhythm` сохраняется, независимые жёсткие физические запреты (`pier_gap_below_0.45m`, `spacing_out_of_physical_bounds`) не обходятся (`bad_phys_ok=false`).
- **Отрицательный результат по линковке (`links_f1`):** при строго раздельных синонимах обучения и проверки (`parser_data.py` без пересечения шаблонов со `stress_ru100.json`) оба маленьких скорера с нуля проседают, а `HybridBinder` (`0.1364`) хуже `PureNeuralParser` (`0.5727`). Это аргумент в пользу предобученного русского энкодера (`rubert-tiny2`) для связывания клауз с комнатами в целевой системе.

## 8. Воспроизводимый `replay` со строгими симметричными допусками (`outputs/gf862/parser/replay/`)

Исходная версия 1 (`outputs/gf862/parser/{raw.json,summary.json,freeze.sha256,best.svg,failures.svg,stress_ru100.json,stress_ru100.sha256}` и все `parser/*.py`) сохранена **неизменной** и продублирована в `outputs/gf862/parser/initial/` (`initial.sha256`, 14 записей OK). Версия 1 и `replay` проверяются независимо.

### 8.1. Исправленные ошибки подсчёта (`tools/hybrid/gf862/parser/replay.py`)
1. **Единые допуски по виду ограничения** (вместо `<= 0.05` для `pure` и `<= 0.011` для всех типов в `hybrid`):
   - `width_m`, `height_m`, `sill_m`, `gap_m`, `plinth_m` (`m`) → **`±0.01 м`**;
   - `spacing_mm` (`mm`) → **`±1.0 мм`**;
   - `lux` (`lux`) → **`±1.0 лк`**;
   - `rays` (`rays`) → **`±1.0 луч`**.
2. **Запрет частичного угадывания для чисел:**
   - `hybrid`: строгое 1-к-1 совпадение **количества**, `kind`, `unit` и **обеих границ** (`min` и `max`, `None` отдельно от `0.0`); лишнее предсказанное число проваливает `num_ok_eff` и `all_exact`.
   - `pure`: убраны `any(...)`, `0.05` и `g["min"] or g["max"] or 0.0`; один скаляр может совпасть **только** при `len(gold) == 1`, с проверкой обеих заданных границ и допуска по `kind`. *(Ограничение модели: `num_head` выдаёт один нетипизированный скаляр, поэтому при строгом требовании типа и единицы точность `pure` равна **`0/59 = 0.0000`**; совпадения `r03`/`r19` на `2 мм`/`0 мм` при обучении на `sp / 100.0` являются случайными попаданиями скаляра `~1.0–1.5` в окно `±1.0`.)*
3. **Симметричный `all_exact` и `exception_exact`:** оба требуют одновременно `flags_ok` (включая `has_except`, `has_conflict`, `has_impossible`, `refusal`), `links_ok`, `num_ok_eff` и `refusal_ok` (`none` / `impossible_size` / `conflicting_clause`). В `exception_exact` больше нельзя пройти с лишним ложным флагом или ошибкой отказа.
4. **Без округления в `raw.json`:** числа сохранены в полном `float64` с `kind`, `unit`, `min`/`max` и `tolerance`.

### 8.2. Проверка идентичности предсказаний (те же семена, веса и гиперпараметры)
Обучение переиспользует `_stack_rows`, `_train_pure` (`seed=862401`), `_train_hybrid` (`seed=862402`), `epochs=14`, `batch_size=64`, `DATA_SEED=862411`, `VAL_SEED=862412` без правок:
- `pure_neural`: **`100/100`** `flags`, **`100/100`** `links`, **`100/100`** `refusal`, **`100/100`** `numbers` (`all_identical=true`).
- `hybrid_binder`: **`100/100`** `flags`, **`100/100`** `links`, **`100/100`** `refusal`, **`100/100`** `numbers` (`all_identical=true`).

### 8.3. Сравнение `v1` → `replay` (`N=100`, 1 поток CPU)

| Метрика | `Pure` v1 → replay | `Hybrid` v1 → replay |
|---|---:|---:|
| `structure_exact` | `0.38 → 0.38` | `0.97 → 0.97` |
| `numeric_exact_tol` (`59` фраз) | `0.0169 → 0.0339` *(нетипиз. скаляр; `0.0` с типом)* | `0.8475 → 0.8305` |
| `refusal_f1` / `refusal_code_exact` | `0.32 / 0.79` (без изм.) | `0.9474 / 0.98` (без изм.) |
| `links_f1` / `links_exact` | `0.5727 / 0.46` (без изм.) | `0.1364 / 0.09` (без изм.) |
| `exception_exact` (`20` фраз) | `0.00 → 0.00` | `0.05 → 0.05` |
| **`all_exact`** | **`0.05 → 0.04`** | **`0.05 → 0.04`** |
| `latency_ms_per_phrase` | `15.285 → 16.169 мс` | `2.415 → 2.127 мс` |

Причины всех 4 расхождений по отдельным фразам:
- `Pure`: `n01` (`True → False`, `ok: True → False`: `1.861478…` vs `1.85 ± 0.01`); `r03` (`False → True`: `1.497193…` vs `2 ± 1 мм`, случайное попадание масштаба); `r19` (`False → True`: `0.988738…` vs `0 ± 1 мм`, случайное попадание масштаба).
- `Hybrid`: `r20` (`True → False`, `ok: True → False`: предсказаны два числа `[9.5 м, 4.0 м]` при одном эталонном `[9.5 м]` — отсеяно 1-к-1 проверкой).

### 8.4. Артефакты `outputs/gf862/parser/replay/` (`replay.sha256`, 5 записей OK)
- `pure_neural.pt` (`c3f5b34b…`), `hybrid_binder.pt` (`3026032a…`);
- `splits.json` (`1200 train` / `104 val`, `overlap=0`, `train_texts_sha256=a12ade78…`, `val_texts_sha256=541d4b5b…`);
- `raw.json` (не округлённый `float64`, единицы, допуски, `overrides`);
- `summary.json` (метрики, `latency`, `total_eval_seconds`, `prediction_identity_vs_v1`, SHA).
- TDD-тесты: `tests/test_gf862_parser_replay.py` (в сумме с `test_gf862_parser.py` — **10 passed**; `test_code_rules.py -k "gf862 and (critic or parser)"` — **22 passed**).
