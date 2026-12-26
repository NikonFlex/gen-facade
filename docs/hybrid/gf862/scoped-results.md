# gf#862 · Блок 4 (открытое расширение): контекстные пределы и формальные области `scoped.py`

Статус: **СПЕЦИФИКАЦИЯ ЗАМОРОЖЕНА ДО РЕАЛИЗАЦИИ**  
Зона: `tools/hybrid/gf862/parser/scoped.py`, `tests/test_gf862_scoped.py`, `docs/hybrid/gf862/scoped.md`, `outputs/gf862/parser/scoped.json`.

> Это самостоятельная открытая демонстрация детерминированного этапа **ПОСЛЕ `rules.parse_text`** (без моделей). Замороженные файлы Блока 4 (`rules.py`, `eval.py`, `stress_ru100.json`, `raw.json`, `summary.json`, `replay/`) **не изменяются** и не подгоняются.

## 1. Замороженные входы и ожидания (до написания кода)

Константа запаса опор: `BEARING_RESERVE_M = 0.15` (при задании `wall_width_m` допустимый максимум равен `wall_width_m - 2 * 0.15`). При конфликте **автосжатие запрещено** (`auto_shrink = false`, `applied_diameter_m = null`).

### 1.1. Контекстная проверка круглого проёма (`check_round_opening_fit`)
| # | Текст (проходит через `rules.parse_text`) | Параметры | Ожидание `requested_diameter_m` | Ожидание `allowed_max_m` | Ожидание `status` / `conflict_code` | `auto_shrink` |
|---:|---|---|---:|---:|---|---|
| 1 | `круг 1.6 м в зоне 1.1 м` | — (зона из текста) | `1.6` | `1.1` | `conflict` / `diameter_exceeds_zone` | `false` |
| 2 | `круглое окно диаметром 160 см` | `free_zone_m=1.1` | `1.6` | `1.1` | `conflict` / `diameter_exceeds_zone` | `false` |
| 3 | `круглое окно диаметром 1,6 м` | `wall_width_m=1.8` | `1.6` | `1.5` | `conflict` / `diameter_exceeds_wall_net_width` | `false` |
| 4 | `круглое окно диаметром 1600 мм` | `free_zone_m=1.6` | `1.6` | `1.6` | `ok` / `none` | `false` |
| 5 | `в зоне 1,1 м круглое окно 900 мм` | — (зона из текста) | `0.9` | `1.1` | `ok` / `none` | `false` |
| 6 | `круглое окно диаметром 160 см` | `wall_width_m=1.9` | `1.6` | `1.6` | `ok` / `none` | `false` |
| 7 | `круглое окно диаметром 1,6 м` | `wall_width_m=0.2` | `1.6` | `-0.1` | `conflict` / `non_positive_zone` | `false` |

### 1.2. Формальная область запрета и исключения (`build_feature_scope` + `apply_feature_to_zone`)
| # | Текст (проходит через `rules.parse_text`) | Участок стены | Элемент | Ожидание `allowed` | Ожидание `status` / `conflict_code` |
|---:|---|---|---|---|---|
| 8a | `без рустов, кроме цоколя` | `wall` | `русты` | `false` | `forbidden` / `feature_forbidden_in_zone` |
| 8b | `без рустов, кроме цоколя` | `upper_wall` | `русты` | `false` | `forbidden` / `feature_forbidden_in_zone` |
| 8c | `без рустов, кроме цоколя` | `plinth` | `русты` | `true` | `allowed_exception` / `none` |
| 8d | `без рустов, кроме цоколя` | `wall` | `наличники` | `true` | `ok` / `none` |
| 9a | `без пилястр, кроме входной зоны` | `wall` | `пилястры` | `false` | `forbidden` / `feature_forbidden_in_zone` |
| 9b | `без пилястр, кроме входной зоны` | `entry` | `пилястры` | `true` | `allowed_exception` / `none` |

## 2. Фактические результаты открытой демонстрации (`outputs/gf862/parser/scoped.json`)

- `SHA-256` раздела 1 (до написания кода): `dcc063606271065b864582d29af23d71208de53fa8617bef04ae1ff27cf00172` (`outputs/gf862/parser/scoped_spec.sha256`).
- `SHA-256` результата `outputs/gf862/parser/scoped.json`: `32d8eb84276f8df46705ea4901fb18e7867e329e270190112c45475e20319ac8` (`outputs/gf862/parser/scoped_json.sha256`).
- Модели **не использовались** (`uses_models: false`); старые файлы и заморозки (`initial.sha256`, `replay.sha256`) проверены `sha256sum -c` — OK.
- Проверки: `pytest tests/test_gf862_scoped.py` — **4 passed** (TDD `red → green`); `pytest tests/unit/test_code_rules.py -k "gf862 and (critic or parser)"` — **23 passed**; `ruff check` / `ruff format` — OK.
- **Все 13/13 сценариев** (7 проверок круглых проёмов + 6 проверок `build_feature_scope` / `apply_feature_to_zone`) совпали с замороженными ожиданиями раздела 1 (`auto_shrink=false`, `applied_diameter_m=null` при каждом конфликте).
- **Побочная находка в замороженном `rules.py:66` (не правился ради сохранности заморозки):** `_SPLIT_RE = re.compile(r"[.;]|,\s*(?=(?:кроме|но|а)\b)")` режет текст по десятичной **точке** внутри чисел. Для `"круг 1.6 м в зоне 1.1 м"` вызов `parse_text` вернул клаузы `['круг 1', '6 м в зоне 1', '1 м']` и `parsed_numbers=[6.0 м, 1.0 м]` (в отличие от запятой `1,6 м`). В `scoped.py` это видно прямо в поле `parsed_numbers` отчёта `scoped.json`, а контекстное извлечение `requested_diameter_m=1.6` / `allowed_max_m=1.1` выполнено по полной нормализованной строке без автосжатия. В будущей версии `rules.py` точку между цифрами нужно исключить из разделителя (`(?<!\d)\.(?!\d)`).
