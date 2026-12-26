# Детерминированный верификатор генерации (gf#862, Блоки 2/3/6)

Реализация: `tools/hybrid/gf862/core/verifier.py`.
Тесты: `tests/test_gf862_verifier.py`.
Основание: `docs/hybrid/gf862/protocol.md` (§2 и §3).

## Замороженные SHA-256

- `tools/hybrid/gf862/core/verifier.py`: `81449e249b6eebd316efe5fd7097a85bb622ddedde3c6be0399354690f21b965`
- `tests/test_gf862_verifier.py`: `d7c6615204bd7bb8397438018b7df67ead6ab06ac3fe04e2ed8c4074208c8940`

## API

- `verify(plan, walls) -> dict`:
  - возвращает `{geo, structure, valid, brief, full, head, axis, corner, axisPairs, beyond, wide, more3, shaped, offGrid, incompatible, errors}`,
  - `valid = geo and structure`, `full = valid and brief`, `beyond = more3 or shaped or incompatible` (`offGrid` в `beyond` и `incompatible` не входит),
  - `offGrid`: выход координат/размеров (`x`, `w`, `y`, `y + h`) за сетку 5 см,
  - `incompatible`: только несовместимость осей по `checkGrid` (две оконные оси на одной стене с зазором центров `<= 0.1500001` при `gap > EPS` или `|w1 - w2| > EPS`),
  - `errors`: список словарей `{"code": str, "rows": list[int]}`; каждый отказ адресует минимум одну строку (`row`),
  - промежуточные расчёты не округляются; базовый допуск `EPS = 1e-7`.
- `different(walls1, walls2) -> bool`:
  - `True`, если на каком-либо адресе `(wall, floor)` изменилось число окон, либо `|w1 - w2| >= 1.0 - EPS`,
  - либо на `>= 2` адресах изменились форма, центр окна на `>= 0.30 - EPS` м или ширина на `>= 0.30 - EPS` м.
- `portfolio(samples) -> list[int]`:
  - `samples`: список словарей `{"walls": ..., "metrics": verify(...)}`,
  - возвращает 0-based индексы первой по порядку попарно различной тройки с `metrics["full"] == True`, иначе пары, иначе одиночки, иначе `[]`.

## Нумерация строк (`row`)

0-based:
1. Сначала по одному заголовку на каждую стену: `0 .. len(plan["walls"]) - 1` (для `wall_count`, `wall_length`, `corner_belt`, а также `empty`, `lit_walls`, `glazing_ratio`).
2. Далее подряд по одной записи на каждый `plan["walls"][i]["spans"][j]` в порядке `(i, j)`.

## Пороги и формулы

| Константа | Значение | Смысл |
|---|---|---|
| `EPS` | `1e-7` | Допуск сравнения без округления промежуточных значений |
| `FLOOR_HEIGHT_M` | `3.0` | Высота этажа (м), `y` абсолютный от земли, `floor` 0-based |
| `GRID_STEP_M` / `GRID_TOL_M` | `0.05` / `1e-6` | Сетка 5 см (`x`, `w`, `y`, `y + h`) для отдельного флага `offGrid` (не входит в `incompatible`/`beyond`) |
| `EDGE_MARGIN_M` | `0.15` | Отступ от краёв стены и `span` `[lo, hi]` |
| `PIER_MIN_M` | `0.20` | Минимальный простенок между окнами на одном `(wall, floor)` |
| `MAX_WINDOWS_PER_ROW` | `2` | Максимум окон на одном адресе `row` |
| `HEAD_SPREAD_MAX_M` | `0.10` | Разброс верха (`y + h`) на `(wall, floor)` при `>= 2` окнах |
| `CORNER_BELT_MAX_M` | `0.10` | `max |belt[i] - belt[(i+1)%n]|` |
| `AXIS_ALIGN_MAX_M` | `0.15` | Допуск расхождения центров окон на совместимых `span` |
| `AXIS_COMPAT_GAP_M` | `0.1500001` | Порог зазора между центрами для `checkGrid`-совместимости (`incompatible`) |
| `CATALOG_MAX_SIZES` | `3` | Лимит уникальных габаритов `(round(w*20), round(h*20))` (`more3`) |
| `WIDE_MIN_WIDTH_M` | `2.4` | Широкое окно от опоры до опоры (`lo+0.15 .. hi-0.15`, отдельно от `incompatible`) |
| `OCCUPIED_MIN_AREA_M2` | `0.8` | Минимум площади остекления для `living`, `kitchen`, `bedroom` |
| `LIGHT_SPAN_MIN_W_M` | `0.9` | Ширина пролёта для адресации ошибки `room_light` (иначе все `span` комнаты) |
| `UNLABELLED_MIN_LIT_WALLS` | `2` | Минимум освещённых стен для неразмеченных планов |
| `UNLABELLED_MIN_GLAZING_RATIO` | `0.05` | Минимальная доля остекления от прямоугольной площади всех стен |
| `DIFF_ADDR_THRESHOLD_M` | `0.30` | Порог смещения центра или ширины для зачёта адреса в `different` |
| `DIFF_WIDTH_JUMP_M` | `1.0` | Скачок ширины на одном адресе в `different` |
| `DIFF_MIN_ADDRESSES` | `2` | Минимум изменённых адресов в `different` |

Коэффициенты площади по форме (`WindowShape`):
- `rect`: `1.0 * w * h`
- `round`: `(pi / 4) * w * h`
- `arch`: `0.9 * w * h`
- `slope`: `0.8 * w * h`

Оси (`axis`, `axisPairs`): сравниваются только совместимые пары `span` на одной стене с совпадающими `lo`, `hi` (в пределах `EPS`) на этажах `0` и `1` и равным ненулевым числом окон.

Двери `plan["walls"][i]["doors"]` трактуются как `[x_left, width]` (проверено по `outputs/gf862/data/base.json`).

Флаг `wide` вычисляется отдельно от `incompatible`: окно от `lo + 0.15` до `hi - 0.15` (в пределах `EPS`) шириной `>= 2.4 - EPS`.

## Коды ошибок (`ErrorCode`)

- **GEO_CODES (`geo`):** `empty`, `wall_count`, `wall_length`, `bad_row`, `bad_shape`, `bad_floor`, `bad_size`, `wall_bounds`, `edge_margin`, `floor_bounds`, `span_bounds`, `door_overlap`, `row_count`, `overlap`, `pier`.
- **STRUCTURE_CODES (`structure`):** `head_spread`, `corner_belt`, `axis_align`.
- **BRIEF_CODES (`brief`):** `room_light`, `lit_walls`, `glazing_ratio`.

## Проверка

- `ruff format --check tools/hybrid/gf862/core/verifier.py tests/test_gf862_verifier.py` — чисто (`2 files already formatted`).
- `ruff check tools/hybrid/gf862/core/verifier.py tests/test_gf862_verifier.py` — чисто (`All checks passed!`).
- `pytest tests/test_gf862_verifier.py -v` — `8 passed in 0.82s` (включая раздельные проверки `offGrid` без `incompatible`/`beyond` и осевой несовместимости `incompatible`/`beyond` при `offGrid=False`, а также smoke на первой train-записи `outputs/gf862/data/base.json`, если файл присутствует).
- `pytest tests/unit/test_code_rules.py -v -k 'test_gf862_verifier or core/verifier'` — `2 passed, 1200 deselected in 1.77s`.
