# gf#862 · Блок 1: Гибкая Архитектурная Решётка, `round-trip`, Режим 2 E2E и SVG

Статус: **завершён** (пересчёт с E2E-проверкой Режима 2 и исключением пустых домов из успехов, 24.12.2026 UTC, строго `split == "train"`, 1 поток CPU, 0 отказов, 0 потерь).

## 1. Модель представления (`tools/hybrid/gf862/grid/`)

- **Модульный шаг:** `GRID_STEP_M = 0.05 м`.
- **Высотные группы (`ElevationGroup`):** по `WallRun.part` (либо `(floors, eaves_m)` без `runs`); на каждую пару `(group_id, floor)` задаются `head_by_floor`, `sill_std_by_floor`, `sill_floor_by_floor`, `clerestory_by_floor`.
- **Локальные знаковые остатки:** при `|head_residual_m| <= 0.05 м` остаток обнуляется и проём декодируется в общий горизонт этажа; при `|head_residual_m| > 0.05 м` хранится квантованный локальный остаток (`is_head_exception=True`).
- **Оси стены (`WallAxisPlan`):** строгий `symmetric_mirror` (относительно `L / 2`, допуск `0.05 м`), строгий `regular_rhythm` (`step_m >= 0.40 м`, допуск `0.05 м`), иначе `free_asymmetric` на сетке `5 см`.
- **Пролёты и опоры (`axis_span`):** `[span_start..span_end]`; широкие пролёты (≥ 2 покрытых осей) сохраняют несущие опоры `supports`.
- **Проёмы, формы, фактура:** окна и двери (`window`, `door`, `garage_door`), формы `rect | round | arch | slope` (из `VariantKind.ARCH/OVAL/SLOPE`), шаг метрической фактуры `spacing_mm`.
- **Режим 2 (`mode2=True`):** внешние проёмы плана сопоставляются с элементами листа на той же стороне; любые несопоставленные внешние проёмы плана добавляются явными `GridPrimitive(..., added_from_plan=True)` без дубликатов. При `fixed_from_plan=True` `decode_house` возвращает точные float-координаты `plan_x_m`, `plan_width_m`, а `render_walls` пишет их в `data-x`/`data-w` с точностью `:.12g`.

## 2. Безопасность сплитов и заморозка (SHA-256)

Проверка `split == "train"` выполняется **по заголовку файла до `json.loads`** (`_peek_split`); `val` и `test` не парсятся.

- **Код (`tools/hybrid/gf862/grid/`):**
  - `__init__.py`: `5401050b589a6c04f652520f1194888d0d0c0670358e241746b0ed88cd4c1dce`
  - `codec.py`: `d71a3d9467b41c39fbfca4459f31a4527d53ee845adf973e02045d604fe9aa55`
  - `render.py`: `2d6d7912a340c3d3cedb45628b707840422c089bea2e77f83840389dd105c168`
  - `roundtrip.py`: `5d42b82972394b0591636fa4a97f5388a48148b9cf3f7fd576ea89babed835d3`
  - `schema.py`: `bd8547737844c5da3a785dbf412eb52e0d97a0f9d834689933281778b6bc92ab`
- **Артефакты (`outputs/gf862/grid/`):**
  - `raw.json`: `964d0c1029bc5f32e046324faf42d3b2da3ca5bf6ff1efa219b0a5f61820e7cf`
  - `mode2_raw.json`: `abc604276ce6d92aec76ecb55d071381ba4ebc527b842504fe171bbee1d769d1`
  - `summary.json`: `6b936d34147d375896f3df5ca979159569306a09c488a016b334ec1561d9172a`
  - `svg/`: `RESIDENTIALhouse_mesh0059.svg`, `RESIDENTIALhouse_mesh0060.svg`, `RESIDENTIALhouse_mesh0067.svg`, `st-100804.svg`, `st-102359.svg`, `st-102480.svg`

## 3. Результаты Режима 1 (`round-trip`, основной расчёт — ВСЕ проёмы)

Вход: **67 `manual/train`** + первые **100 `BuildingNet/train`** по имени (отказов: **0**, потерь проёмов: **0**). **2 пустых дома** в `BuildingNet/train` вынесены в `houses_empty` и **не засчитываются в `houses_ok`**.

| Срез | Домов | `houses_ok` (`not empty`, `p95≤5 см`, 0 потерь) | Пустых | Проёмов (окна / двери) | `p50` / `p95` / `max`, м | Без остатков `p50` / `p95` / `max`, м | Жёсткий контроль `p50` / `p95` / `max`, м | Исключения верха (`>5 см`) | Оси (`mirror`/`regular`/`free`) | Широких пролётов |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `manual/train` | 67 | 54/67 | 0 | 685 (567 / 118) | 0.0245 / 0.0496 / 0.0726 | 0.0251 / 0.0520 / 0.0726 | 0.0248 / 0.3315 / 1.7851 | 208 (30.4%) | 30 / 7 / 277 | 19 |
| `BuildingNet/train` | 100 | 88/100 | 2 | 2 202 (1 885 / 317) | 0.0231 / 0.0428 / 0.0715 | 0.0238 / 0.0495 / 0.0715 | 0.0534 / 1.5200 / 3.1528 | 1 334 (60.6%) | 26 / 10 / 654 | 159 |
| **Всего** | **167** | **142/167** | **2** | **2 887 (2 452 / 435)** | **0.0233 / 0.0456 / 0.0726** | **0.0244 / 0.0500 / 0.0726** | **0.0359 / 1.3875 / 3.1528** | **1 542 (53.4%)** | **56 / 17 / 931** | **178** |

## 4. Сквозная проверка Режима 2 (`plan → primitive → decode_house → SVG`, допуск `1e-8 м`)

**Ограничение прежней проверки:** предыдущий `_plan_opening_preservation` сверял лишь копию `grid.plan_openings`, что не доказывало прохождение каждого планового окна через примитив, `decode_house` и SVG. Заменено сквозной проверкой `verify_mode2_e2e` по `(side_index, x, width)` **с учётом кратностей** и допуском `1e-8 м`; все пары ожидаемых и фактических проёмов сохранены в `outputs/gf862/grid/mode2_raw.json`.

| Срез | Домов | Окна плана (ожид. / decode / SVG / добавл. / потери) | Двери плана (ожид. / decode / добавл. / потери) | SVG всего (ожид. / совп. / потери) |
|---|---:|---:|---:|---:|
| `manual/train` | 67 | **462 / 462 / 462 / 0 / 0** | 115 / 115 / 0 / 0 | 577 / 577 / 0 |
| `BuildingNet/train` | 100 | **889 / 889 / 889 / 0 / 0** | 225 / 225 / 0 / 0 | 1 114 / 1 114 / 0 |
| **Всего** | **167** | **1 351 / 1 351 / 1 351 / 0 / 0** | **340 / 340 / 0 / 0** | **1 691 / 1 691 / 0** |

## 5. Проверки

- `ruff format --check tools/hybrid/gf862/grid tests/test_gf862_grid.py` → чисто.
- `ruff check tools/hybrid/gf862/grid tests/test_gf862_grid.py` → `All checks passed!`.
- `pytest tests/test_gf862_grid.py -q` → **12 passed** (без зависимости от локального `data/`).
- `pytest tests/unit/test_code_rules.py -k 'gf862 and grid' -q` → **6 passed**.
