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
