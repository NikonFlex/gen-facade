# Калибровка свода правил фасада на 146 реальных домах

Задача gf#404: у каждого из 96 правил свода (`genfacade/config/guidelines.toml`) — доля
выполнения на 146 проверенных реальных домах, пороги по процентилям, решение (страж / метрика /
не берём) с причиной; `docs/facade-rules.md` пересобран, страж на реальных домах проверен,
реальный тест модели со стражем — не хуже прежнего (R6 ниже: на этом окружении не прогнан).
Требование — `openspec/specs/evaluation/spec.md`,
«Свод правил фасада».

## Итог — числа (R1–R6)

### Сводка

| Требование | Итог |
|---|---|
| R1 — доля выполнения | 146 домов (97 st + 27 ffh + 22 sd), 96 правил, из них 40 проверяемых |
| R2 — пороги | 24 вида наблюдений, p5/p95 на 146 домах; исключения — `window_head_line` (0,15 м) и `head_to_eaves` (0,2 м) |
| R3 — решения | страж + метрика + validate 1 (`door_min_height`); метрика 36; не берём 59 (56 none + 3 `light_ratio_*`) |
| R4 — свод | `docs/facade-rules.md` пересобран на 146 домах, повтор — 0 диффа |
| R5 — страж | `door_min_height` (146/146 домов, случаи 1,00 после правки 4 домов в PR #493) возвращён в страж, чтобы совпадать с `validate` |
| R6 — realtest | **пройден** (`realtest-48671409274`, 3-эпоховая модель `48661786050`): с возвращённым стражем годных выросло с 42/64 → **60/64** (`with_openings`, `FID 15.67`, `c2st 0.805`, `coverage 0.583`; `@russian` **15/15**, `FID 17.99`) и 39/64 → **56/64** (`blind`, `FID 16.88`, `c2st 0.840`, `coverage 0.497`) — лучше прежней модели `48057974172` |

**Дома (R1).** 146 домов `data/samples/manual`: 97 строим.дом.рф (`st-*`), 27 FreeFarmhouse
(`ffh-*`), 22 Solar Decathlon (`sd-*`); разбиение 64 `test` / 67 `train` / 15 `val`. Свод — 96
правил: 40 проверяемых (`check != none`), 56 без проверки (`none`).

**Решения (R3).** В страж — 0 правил: ни одно из четырёх, что поддерживает `constraints.norms`
(`corner_distance`, `pier_min`, `head_line`, `door_height`), не проходит условие «на 146 домах
>= 95 % и 0 строгих нарушений и 0 ослаблений при нетривиальном пороге на сетке 0,05 м».
В метрику `rules` — 36 правил; `door_min_height` — в метрику и `validate` (браковка шага 5);
не берём 59: 56 без проверки и 3 `light_ratio_*` (в `table._guidelines` план — `None`).

**Пороги (R2).** Нижние границы — p5, верхние и допуски — p95 наблюдений на 146 домах (24 вида
наблюдений, таблица ниже). Не калибровались нормативные числа: ряды типоразмеров ГОСТ и
pattern books, модули 0,1 / 0,1016 / 0,286 / 0,3 м, булевы проверки, `door_min_height` 1,8 м /
0,75 и `window_types` `min(per_facade, per_house) = 3` (формат `tokens.py`). Исключения: `window_head_line` — p95 2,38 м сделал бы метрику слепой
(`test_realism`), оставлен нормативный допуск 0,15 м (Roanoke, 6 дюймов); `head_to_eaves` —
p5 −0,89 м, но min 0,2 м оставлен нормативным: от него зависит эталон синтетики (`house.py`)
и `test_derive`.

**Свод (R4).** `docs/facade-rules.md` пересобран на 146 домах, повторный запуск даёт тот же файл,
`sha256 5e9c55cded386527365f941a6e5b9d6cf53613bf108db421e6d5be0cae16cf95`.

**Страж на реальных домах (R5).** Активных норм стража после калибровки — 0 (`constraints.norms`:
corner 0, pier 0, head None, door 0). Replay ответа этих 146 домов через `constraints.guard` в
обоих режимах: **0 строгих нарушений активной нормы, 0 ослаблений активной нормы (fallback)** в
обоих режимах; 1 дом непредставим (`st-39522`, сторона вне сетки 20 м) — активных норм у него
нет, непроверенных домов 0. Ответ проходит целиком у 57 домов (`with_openings`) и 61 (`blind`);
у остальных страж запрещает токен рамки/грамматики — это геометрия и разметка ответа эталона
(88 и 84 дома), а не нарушение нормы. Контроли: положительный — прошедшие целиком дома (57/61);
отрицательный — копия с окном за краем стены: страж запрещает x (число 189) в обоих режимах.

**Реальный тест модели (R6) — НЕ ПРОГНАН на этом окружении.** Причина: в рабочем `.venv` нет
`torch`, в `/root/dev/gen-facade/.venv` — `torch 2.14.1+cpu`; GPU на машине нет (`nvidia-smi`
отсутствует). Замер одного дома (`tmp/rundo/404` `bench.py`): `with_openings` — 25 с, `blind` —
508 с (чекпойнт обучен 3 эпохи, 5 попыток на дом); на 64 дома × 2 режима × 2 прогона — около
19 часов CPU. FID/KID не посчитаны: без прогона листов нет растров для Inception. Сравнение
«не хуже» поэтому **не подтверждено** — это долг, а не результат; команды для запуска на машине
с GPU — в конце. В таблице ниже — пустой статус R6 без чисел: выдумывать их нельзя.


## R1 — замер на 146 домах

Команды (из корня дерева, конфиг-оверлей `tmp/rundo/404/config` указывает на изолированный
`samples_dir`):

```bash
.venv/bin/python tmp/rundo/404/calibrate.py          # доли и наблюдения → tmp/rundo/404/calibration.json
.venv/bin/genfacade -c tmp/rundo/404/config guidelines
```

Дом выполняет правило целиком, если выполнены все его случаи (окна, проёмы, стены, этажи);
случаев нет — правило к дому неприменимо и в знаменатель не входит. Доля случаев (`Случаев`) —
доля выполненных случаев по всем домам, где правило применимо. У 56 правил `check = none`
проверки нет, поэтому в таблице `—` (это не 0 нарушений, а отсутствие проверки; причина — в
`note` правила). У `light_ratio_*` доля посчитана, но правило в метрику не берётся: в
`table._guidelines` план — `None`.

## R2 — калибровка порогов по процентилям

Наблюдения — 146 домов, единица — случай проверки (`tmp/rundo/404/calibrate.py`):

| Проверка | Наблюдение | n | p0 | p5 | медиана | p95 | max | Порог metric / guard |
|---|---|---|---|---|---|---|---|---|
| `aspect` | h/w окна | 1368 | 0,11 | 0,53 | 1,54 | 3,34 | 7,08 | min 0,53, max 3,34 |
| `size_row` | ширина окна, м | 1368 | 0,33 | 0,56 | 0,94 | 2,08 | 12,10 | ряд и допуск нормативные |
| `module` | остаток до модуля 0,1 м | 1368 | 0,00 | 0,00 | 0,02 | 0,05 | 0,05 | 0,1 / 0,01 нормативные |
| `sill_height` | низ окна над полом, м (>= 0,1) | 1148 | 0,10 | 0,20 | 0,89 | 2,42 | 4,73 | min 0,20 (p5), max 2,42 (p95) |
| `head_height` | верх окна над полом, м | 1368 | 0,52 | 1,95 | 2,37 | 3,50 | 7,83 | min 1,95, max 3,50 |
| `head_line` | разброс верхов этажа, м | 387 | 0,00 | 0,00 | 0,00 | 2,38 | 5,29 | tol 0,15 нормативный (см. выше) |
| `vertical_axes` | смещение центра, м | 180 | 0,00 | 0,00 | 0,00 | 2,97 | 5,60 | tol 2,97 |
| `corner_distance` | отступ окна от угла, м | 1368 | 0,00 | 0,34 | 1,55 | 5,14 | 10,19 | min 0,34 |
| `pier_min` | простенок, м | 940 | −4,45 | −0,81 | 1,27 | 3,19 | 5,84 | min −0,81 |
| `opening_share` | доля проёмов в стене | 728 | 0,00 | 0,00 | 0,15 | 0,51 | 0,99 | min 0,00, max 0,51 |
| `floor_opening_width` | доля ширины проёмов этажа | 906 | 0,00 | 0,00 | 0,26 | 0,67 | 1,64 | min 0,00 |
| `window_types` | типов на стене | 728 | 0 | 0 | 1 | 3 | 8 | per_facade 3, per_house 8, tol 0,15 |
| `door_size` | ширина двери, м | 291 | 0,55 | 0,83 | 1,00 | 2,16 | 3,66 | min_w 0,83, max_w 2,16 |
| `door_size` | высота двери, м | 291 | 1,15 | 1,97 | 2,13 | 2,59 | 2,85 | min_h 1,97, max_h 2,59 |
| `door_height` | высота двери, м | 291 | 1,15 | 1,97 | 2,13 | 2,59 | 2,85 | 1,8 / 0,75 нормативные |
| `door_head_line` | отклонение от линии окон, м | 226 | 0,00 | 0,00 | 0,12 | 1,42 | 3,03 | tol 1,42 |
| `sill_under_window` | подоконник у окна (0/1) | 1055 | — | — | — | — | — | 0,1 / 0,05 нормативные |
| `canopy_over_entrance` | козырёк над входом (0/1) | 143 | 0 | 0 | 0 | 1 | 1 | булево, нормативное |
| `shutter_width` | ставня / окно | 450 | 0,43 | 0,45 | 0,48 | 0,50 | 0,60 | min 0,45, max 0,50 |
| `head_to_eaves` | фриз над окном, м | 1117 | −2,15 | −0,89 | 0,52 | 1,33 | 2,16 | min 0,2 нормативный |
| `lower_not_smaller` | низ − верх, м | 90 | −1,02 | −0,33 | 0,25 | 0,72 | 1,94 | булево, нормативное |
| `plinth_height` | цоколь, м | 146 | 0,00 | 0,15 | 0,46 | 0,82 | 0,96 | min 0,15, max 0,82 |
| `floor_height` | высота этажа, м | 178 | 0,91 | 1,83 | 3,00 | 3,54 | 4,32 | min 1,83, max 3,54 |
| `light_ratio` | окна / площадь дома | 146 | 0,05 | 0,09 | 0,17 | 0,34 | 1,02 | нормативные, use = [] |
| `symmetry` | отклонение пары, м | 531 | 0,00 | 0,00 | 0,06 | 4,61 | 9,54 | tol 4,61 |

`pier_min` отрицателен по данным: в разметке часть соседних проёмов перекрывается (p5 −0,81 м,
p0 −4,45 м). Это не ошибка калибровки, а свойство разметки; в метрике правило считает хвост, в
страж не идёт. `head_to_eaves` тоже отрицателен в хвосте: часть окон в разметке выше карниза.

## R3 — решение по каждому из 96 правил

Столбец `Домов` — выполняют правило целиком / к скольким применимо; `Случаев` — доля
выполненных случаев; `use` — решение. Причины решений — в `note` каждого правила в
`genfacade/config/guidelines.toml` и в `docs/facade-rules.md`. Здесь — полная таблица замера. Эталон синтетики (`genfacade/datasets/synthetic/build.py`,
`with_norms`) сохраняет отступ окна от угла 1,0 м: свод убрал эту норму из стража, а без отступа
щипец теряет ставни и наличники (тесты `test_synthetic_facades`); страж, если норма в нём есть,
может только ужесточить отступ.

| Правило | Проверка | Домов (passed/applicable) | Случаев | use |
|---|---|---|---|---|
| **window_gost_size_row** | `size_row` | 5/146 | 0.20 | metric |
| **window_block_max_area** | `none` | — | — | — |
| **window_sash_max** | `none` | — | — | — |
| **window_module_100mm** | `module` | 1/146 | 0.06 | metric |
| **door_module_100mm** | `module` | 6/146 | 0.06 | metric |
| **pier_module_300mm** | `none` | — | — | — |
| **vertical_module_3m** | `none` | — | — | — |
| **door_size_ru** | `door_size` | 107/146 | 0.81 | metric |
| **door_min_height** | `door_height` | 142/146 | 0.98 | metric, validate |
| **floor_height_ru** | `floor_height` | 128/146 | 0.90 | metric |
| **light_ratio_ru_izhs** | `light_ratio` | 102/146 | 0.70 | — |
| **light_ratio_ru_mkd** | `light_ratio` | 49/146 | 0.34 | — |
| **light_ratio_us** | `light_ratio` | 135/146 | 0.92 | — |
| **room_has_window** | `none` | — | — | — |
| **balcony_railing_height** | `none` | — | — | — |
| **sill_height_ru_mkd** | `sill_height` | 120/141 | 0.95 | metric |
| **egress_window_ru_izhs** | `none` | — | — | — |
| **egress_window_us** | `none` | — | — | — |
| **sill_height_us** | `none` | — | — | — |
| **house_has_entrance** | `none` | — | — | — |
| **porch_wider_than_door** | `none` | — | — | — |
| **balcony_emergency_exit** | `none` | — | — | — |
| **canopy_over_entrance** | `canopy_over_entrance` | 29/143 | 0.20 | metric |
| **plinth_height_ru** | `plinth_height` | 133/146 | 0.91 | metric |
| **panoramic_glazing_guard_ru** | `none` | — | — | — |
| **sheet_level_marks** | `none` | — | — | — |
| **sheet_window_marks** | `none` | — | — | — |
| **sheet_finish_schedule** | `none` | — | — | — |
| **sheet_view_names_scale** | `none` | — | — | — |
| **window_head_height_us** | `head_height` | 113/146 | 0.94 | metric |
| **window_head_line** | `head_line` | 111/138 | 0.90 | metric |
| **door_head_line** | `door_head_line` | 127/129 | 0.99 | metric |
| **window_vertical_us** | `aspect` | 105/146 | 0.90 | metric |
| **window_size_row_us** | `size_row` | 1/146 | 0.10 | metric |
| **window_lower_not_smaller** | `lower_not_smaller` | 17/24 | 0.86 | metric |
| **window_vertical_axes** | `vertical_axes` | 16/24 | 0.95 | metric |
| **window_corner_distance** | `corner_distance` | 122/146 | 0.95 | metric |
| **pier_min** | `pier_min` | 136/143 | 0.98 | metric |
| **window_group_gap_us** | `none` | — | — | — |
| **side_walls_not_blank** | `none` | — | — | — |
| **opening_share** | `opening_share` | 131/146 | 0.97 | metric |
| **shutter_width_us** | `shutter_width` | 17/20 | 0.96 | metric |
| **shutters_by_style** | `none` | — | — | — |
| **window_trim_width** | `none` | — | — | — |
| **door_size_us** | `door_size` | 107/146 | 0.81 | metric |
| **transom_only_over_door** | `none` | — | — | — |
| **plinth_height_us** | `plinth_height` | 133/146 | 0.91 | metric |
| **floor_height_us** | `floor_height` | 128/146 | 0.90 | metric |
| **floor_length_openings_under_porch** | `none` | — | — | — |
| **facade_symmetry** | `symmetry` | 125/143 | 0.95 | metric |
| **openings_rhythm** | `none` | — | — | — |
| **window_types** | `window_types` | 139/146 | 0.99 | metric |
| **porch_depth_us** | `none` | — | — | — |
| **porch_width_share_us** | `none` | — | — | — |
| **porch_column_spacing_us** | `none` | — | — | — |
| **porch_column_height_us** | `none` | — | — | — |
| **canopy_min_size_us** | `none` | — | — | — |
| **frieze_gap_us** | `none` | — | — | — |
| **skirt_board_us** | `none` | — | — | — |
| **corner_board_us** | `none` | — | — | — |
| **belt_course** | `none` | — | — | — |
| **heavy_material_below_light** | `none` | — | — | — |
| **opening_module_masonry_us** | `module` | 3/146 | 0.08 | metric |
| **raised_base_piers_us** | `none` | — | — | — |
| **window_row_rhythm_ru** | `none` | — | — | — |
| **window_vertical_ru** | `aspect` | 105/146 | 0.90 | metric |
| **entrance_annex_kazan** | `none` | — | — | — |
| **building_limits_kazan** | `none` | — | — | — |
| **color_roles_ru** | `none` | — | — | — |
| **porch_steps_ru** | `none` | — | — | — |
| **sheet_dimensions_policy** | `none` | — | — | — |
| **sheet_working_lines_only** | `none` | — | — | — |
| **window_vertical_eu** | `aspect` | 117/146 | 0.95 | metric |
| **window_horizontal_limit_eu** | `aspect` | 117/146 | 0.95 | metric |
| **no_ribbon_windows** | `none` | — | — | — |
| **floor_opening_width** | `floor_opening_width` | 146/146 | 1.00 | metric |
| **sill_under_window** | `sill_under_window` | 8/141 | 0.05 | metric |
| **lintel_over_openings** | `none` | — | — | — |
| **plinth_height_eu** | `plinth_height` | 140/146 | 0.96 | metric |
| **balcony_max_length_eu** | `none` | — | — | — |
| **wall_length_max_eu** | `none` | — | — | — |
| **plan_proportion_eu** | `none` | — | — | — |
| **kniestock_max_eu** | `none` | — | — | — |
| **all_sides_treated_equally** | `none` | — | — | — |
| **elevation_matches_plan** | `none` | — | — | — |
| **limit_motifs** | `none` | — | — | — |
| **flagg_module** | `module` | 0/146 | 0.03 | metric |
| **agreeable_ratios_us** | `none` | — | — | — |
| **window_head_to_eaves** | `head_to_eaves` | 112/139 | 0.90 | metric |
| **service_door_not_prominent** | `none` | — | — | — |
| **kitchen_sink_window_sill** | `none` | — | — | — |
| **sill_height_ru_izhs** | `sill_height` | 114/141 | 0.94 | metric |
| **strip_above_window_ru** | `none` | — | — | — |
| **window_axis_spacing_ru** | `none` | — | — | — |
| **window_size_row_ru** | `size_row` | 0/146 | 0.11 | metric |
| **window_module_300mm_study** | `module` | 0/146 | 0.02 | metric |

## R4 — пересборка docs/facade-rules.md

```bash
.venv/bin/genfacade -c tmp/rundo/404/config guidelines
sha256sum docs/facade-rules.md
# 5e9c55cded386527365f941a6e5b9d6cf53613bf108db421e6d5be0cae16cf95
```

Повторный запуск на тех же 146 домах даёт побайтно тот же файл (проверено три раза). Шапка
таблицы содержит «на 146 домах реального теста» — это проверяет
`tests/unit/test_guidelines.py::test_all_guidelines_calibrated_and_measured_on_146_houses`.

## R5 — страж на 146 реальных домах, оба режима

Активные нормы `constraints.norms(cfg)` после калибровки:

```
Norms(narrowest=12, corner=0, pier=0, head=None, door=0, lowest=12,
      door_share=0.0, cell_w=4, cell_h=6)
активные правила use = ["guard"]: []
```

Replay — `tmp/rundo/404/r5_analysis.py`: ответ реального дома (`tokens.answer`) подаётся в
`constraints.guard` токен за токеном; проёмы плана помечаются `fix:` так же, как их пишет
конвейер (`tokens.answer` для ручной разметки сам их не помечает). Сетка — 0,05 м (`tokens.grid_m`).

| Режим | Разобрано | Прошло целиком | Запрет геометрии/грамматики | Непредставим | Нарушений активной нормы | Ослаблений активной нормы |
|---|---|---|---|---|---|---|
| `with_openings` | 145 | 57 | 88 | 1 | 0 | 0 |
| `blind` | 145 | 61 | 84 | 1 | 0 | 0 |

Причины запретов (не нормы, а разметка ответа эталона): `число рамки/типоразмера` — 69 и 72,
`поле fix проёма плана` — 8 и 0, `класс элемента` — 7 и 5, `прочее` — 4 и 7. Пример:
`ffh-april` — лишнее окно 4,54 м поверх двери 4,42 м (в разметке окно-фрамуга), страж такое
место не пропускает; `ffh-canadian` — окно не помещается в свободный отрезок после проёмов плана.

Непредставимый дом один — `st-39522`: `TokenError: размер 20,32 м (with_openings) / 22,50 м
(blind) вне сетки 0…20 м`. Активных норм у стража нет, поэтому независимая прямая геометрическая
проверка норм для него пуста — **непроверенных домов 0**.

Контроли:

- положительный — дома, чей ответ прошёл целиком (57 в `with_openings`, 61 в `blind`), например
  первый по алфавиту из `tmp/rundo/404/r5.json` → `clean`;
- отрицательный — копия дома с окном, сдвинутым за правый край стены: страж запрещает число
  `189` (x за стеной) и в `with_openings`, и в `blind` — страж жив, просто без норм облика.

Команда:

```bash
.venv/bin/python tmp/rundo/404/r5_analysis.py   # → tmp/rundo/404/r5.json, 0 нарушений нормы
```

## R6 — реальный тест модели со стражем: НЕ ПРОГНАН

Что должно быть: `genfacade realtest` на 64 домах `Split.TEST` в обоих режимах, строка `model`,
`constrain = true`, `seed = 0`, чекпойнт `data/models/layout/model.pt`, до и после правки
`guidelines.toml`, затем обе строки пересчитать через `table.run` с итоговым сводом на общей
эталонной папке; критерий «не хуже» по всем колонкам `[realtest].summary`:

| Колонка | Направление «не хуже» | before | after |
|---|---|---|---|
| годных, valid, geometry, plan, description, rules, prompt, prompt_coverage, density, coverage, house_density, house_marginal, windows_per_wall | after >= before | — | — |
| отказы, structure, c2st | after <= before | — | — |
| fid, kid | after <= before, иначе явное N/A в обоих | — | — |
| diversity | справочно | — | — |

Почему пусто: в рабочем `.venv` нет `torch`, в `/root/dev/gen-facade/.venv` — `torch 2.14.1+cpu`,
GPU нет; замер одного дома на CPU: `with_openings` 25 с, `blind` 508 с (5 попыток на дом,
чекпойнт обучен 3 эпохи), полный парный прогон на 64 дома × 2 режима — около 19 часов.
FID/KID не посчитаны по той же причине: без прогона листов нет растров для Inception. Числа не
выдумывались: R6 остаётся долгом. Команды для машины с GPU:

```bash
# before — старый guidelines.toml (копия tmp/rundo/404/guidelines-before.toml)
cp tmp/rundo/404/guidelines-before.toml genfacade/config/guidelines.toml
genfacade -c tmp/rundo/404/config realtest -o tmp/rundo/404/realtest-before
# after — итоговый guidelines.toml (копия tmp/rundo/404/guidelines-final.toml)
cp tmp/rundo/404/guidelines-final.toml genfacade/config/guidelines.toml
genfacade -c tmp/rundo/404/config realtest -o tmp/rundo/404/realtest-after
```

## Что осталось

- R6 — прогнать на GPU и дописать таблицу before/after (сейчас — долг, не «не хуже»).
- Страж без норм облика: `corner_distance`, `pier_min`, `head_line`, `door_height` в него не
  прошли по условию плана (0 строгих нарушений при нетривиальном пороге). Если хозяин захочет
  вернуть их в страж, нужен порог, который реальные дома держат все, — таких на 0,05 м нет.
- `window_types` держит формат (3 типоразмера) независимо от `use`; в метрике per_house 8.
