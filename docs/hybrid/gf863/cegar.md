# gf#863 · Блок 4: Направленный ремонт по физико-геометрическому контрпримеру (`CEGAR-Inpainting`)

Статус: **ПРОТОКОЛ (до появления `outputs/gf863/protocol.sha256`; тесты, обучение и чтение `ResPlan/val` запрещены до заморозки протокола)**  
Зона: `tools/hybrid/gf863/cegar/`, `tests/test_gf863_cegar*.py`, `docs/hybrid/gf863/cegar.md`, `outputs/gf863/cegar/`.

## 1. Цель и фальсифицируемые гипотезы

На точно тех же **`219` естественных отказах** панели `48 ResPlan/val` из `gf#862`, при **тех же адресных масках `cause`, тех же семенах `862400 + i`, том же бюджете (1 попытка ремонта на отказ) и тех же правилах дублей `verifier.different`**, проверить:
1. **H1 (`logit_bias` vs `blind`):** детерминированное смещение логитов замороженной модели `multi.pt` по знаку и величине типизированного контрпримера (0 обучения) статистически улучшает долю починенных отказов относительно слепой маски `gf#862` (`109/219`).
2. **H2 (`trained_cegar` vs `blind`):** условный `CEGAR-Inpainter`, дообученный **строго на `train`-данных** (`96 ResPlan/train` + `440 base/train`, **0 доступа к `ResPlan/val`/`exam`/`Split.TEST`**), улучшает починку отказов относительно `blind`.
3. **H3 (`trained_cegar` vs `trained_zero_ablation`):** обученная модель реально использует вектор контрпримера, а не просто выигрывает от дополнительного дообучения — при **нулевом контрпримере на тех же обученных весах** результат значимо хуже.
4. **Инвариант локальности:** `changedWalls = 0`, `changedAxes = 0`, `unmasked_edits = 0`, `frozenChanges = 0` во всех 4 ветвях.

## 2. Изоляция данных и запрет утечек

- **До окончания и фиксации обучения (`cegar_model.pt` + `.sha256`):**
  - Файлы `outputs/gf862/data/exam.json`, `outputs/gf862/data/resval.json`, `outputs/gf862/raw/natural/`, `outputs/gf862/raw/multi/` **НЕ читаются**.
  - `Split.TEST` **никогда не читается**.
- **Обучающий пул (строго `split == "train"`):**
  1. `outputs/gf862/data/adapt.json` (`96 ResPlan/train`) + `outputs/gf862/raw/adapt/000..095.json`: естественные пары `(отказавший драфт → валидный full драфт того же дома)` на строках `cause`, где валидный драфт является эталоном восстановления **для того же плана** (без поиска по `val`).
  2. `outputs/gf862/data/base.json` (`440 base/train`): синтетические контрпримеры, построенные из валидных `teacher`/`local` целей (инъекции `room_light`, `lit_walls`, `glazing_ratio`, `head_drift`, `corner_belt`, `axis_shift`, `pier_collision`, `door_overlap`, `span_oob`) с целевым восстановлением повреждённых строк `cause`.
- Список всех обучающих `id`, путей, хэшей и точное разбиение пар `(natural_adapt_pairs, base_synthetic_pairs)` сохраняются в `outputs/gf863/cegar/train_manifest.json` + `.sha256` **до** первого чтения `ResPlan/val`.

## 3. Типизированный вектор контрпримера (`14` каналов на строку)

Строится **исключительно** из `(plan, damaged_walls, damaged_metrics)` без доступа к эталону и без перебора:

| Канал | Имя | Формула / смысл | Знак |
|---:|---|---|---|
| 0 | `room_light_deficit` | `(0.8 - room_area) / 2.0` на строках ошибки `room_light` | `+` нужно больше стекла |
| 1 | `lit_walls_deficit` | `(2 - lit_walls) / 2.0` на заголовках при `lit_walls` | `+` нужно больше освещённых стен |
| 2 | `glazing_ratio_deficit` | `(0.05 - ratio) / 0.05` на заголовках при `glazing_ratio` | `+` нужно больше остекления |
| 3 | `head_drift_signed` | `(ref_head - win_head) / 0.5` на строках `head_spread` (`ref_head` — медиана верхов стенной группы этажа) | `+` поднять верх, `−` опустить |
| 4 | `corner_belt_signed` | `(adj_mean_belt - wall_belt) / 0.5` на заголовках `corner_belt` | `+` поднять пояс, `−` опустить |
| 5 | `axis_shift_signed` | `(partner_cx - win_cx) / 1.0` на строках `axis_align` | `+` сдвинуть вправо, `−` влево |
| 6 | `pier_gap_deficit` | `(0.20 - min_gap) / 0.20` на строках `pier` | `+` увеличить простенок / уменьшить ширину |
| 7 | `overlap_depth` | `overlap_m / 0.5` на строках `overlap` | `+` развести / уменьшить ширину |
| 8 | `span_oob_left` | `max(0, (lo + 0.15) - x) / 0.5` на строках `span_bounds`/`edge_margin`/`wall_bounds` | `+` сдвинуть вправо |
| 9 | `span_oob_right` | `max(0, (x + w) - (hi - 0.15)) / 0.5` | `+` сдвинуть влево |
| 10 | `door_overlap_depth` | `overlap_m / 0.5` на строках `door_overlap` | `+` убрать пересечение с дверью |
| 11 | `floor_oob_signed` | `(floor_lo - y) / 0.5` снизу или `-(y + h - floor_hi) / 0.5` сверху | `+` поднять, `−` опустить |
| 12 | `edge_or_wall_deficit` | максимальный дефицит отступа `wall_bounds`/`edge_margin` | `+` уменьшить/сместить внутрь |
| 13 | `in_cause` | `1.0` если строка в `cause`, иначе `0.0` | бинарная маска адреса |

Все непрерывные каналы `0..12` обрезаются к `[-4.0, 4.0]`.

## 4. Четыре сравниваемые ветви (равный бюджет: 1 попытка на отказ)

Все ветви используют **один и тот же** пул `219` естественных отказов, **те же** маски `cause`, **те же** семена `862400 + i`, **ту же** общую случайную величину `u` в `predict.proposal`, **то же** правило дублей `verifier.different`, **никакого** скрытого поиска, перебора кандидатов или постобработки координат.

1. **`blind`:** точная копия ветви `CAUSE` из `gf862/core/repair.py` на замороженном `outputs/gf862/models/multi.pt`. **Гейт идентичности:** побитное/точное совпадение токенов, стен, метрик и суммы **`109/219`** с `outputs/gf862/raw/natural/`.
2. **`logit_bias`:** замороженный `multi.pt` (**0 обучения**), фиксированное линейное смещение логитов на замаскированных строках `cause` по каналам контрпримера (априорные коэффициенты зафиксированы до чтения `val` и не подбираются по результату):
   - дефицит света (`room_light`/`lit_walls`/`glazing_ratio`): `n=0` штраф `-2.2 * mag`, `n>=1` бонус `+1.6 * mag`, мягкий рост ширины `w` (`+0.12 * mag * idx`);
   - `head_drift_signed`: линейный наклон по `rel_head` (поля `10, 11`) и заголовку `head` (поля `0, 1`) с весом `1.4 * val`;
   - `corner_belt_signed`: линейный наклон по `belt` (поле `2` заголовка) с весом `1.8 * val`;
   - `axis_shift_signed` / `span_oob_left` / `span_oob_right`: линейный наклон по `x` (поля `2, 3`) с весом `1.4 * net_dx`;
   - `pier_gap_deficit` / `overlap_depth` / `door_overlap_depth`: линейный штраф широким проёмам `w` (поля `4, 5`: `-0.22 * mag * idx`) и мягкий штраф `n=2` при тесном интервале (`-1.4 * mag`);
   - `floor_oob_signed`: линейный наклон по `rel_head` (поля `10, 11`) с весом `1.4 * val`.
3. **`trained_cegar`:** `multi.pt` + нулево-инициализированный остаточный адаптер контрпримера `cegar_proj: Linear(14, WIDTH)` (на шаге 0 модель идентична `multi.pt`), дообученный на объединённом `train`-пуле (`adapt` natural pairs + `base` synthetic pairs). Фиксированный рецепт: `seed = 863401`, `AdamW(lr = 5e-4, wd = 1e-2)`, `CosineAnnealingLR`, `batch = 32`, `epochs = 16`, 1 поток CPU, `grad_clip = 1.0`. *(Допускается только адаптер + верхние слои или вся сеть — фиксируем полную сеть с `lr = 5e-4` и `cegar_proj lr = 2e-3` до запуска.)*
4. **`trained_zero_ablation`:** **те же самые веса** `cegar_model.pt`, те же маски и семена, но `cegar_vec = 0` на входе (чистая абляция сигнала контрпримера).

## 5. Метрики и парный bootstrap (строго по 48 домам)

- Парный bootstrap: **`10 000`** выборок с **`numpy.random.default_rng(863)`** по **всем `48` домам `ResPlan/val`** (включая дома без естественных отказов).
- Для каждой пары сравнений (`logit_bias - blind`, `trained_cegar - blind`, `trained_cegar - trained_zero_ablation`, `trained_cegar - logit_bias`) вычисляются:
  - разность `raw_repaired` (доля починенных из `219`, а также среднее по домам);
  - **`repair_rate_ratio`**: **отношение сумм** `sum(arm_repaired) / sum(blind_repaired)` по каждой bootstrap-выборке домов (знаменатель строго по выбранным домам; если в выборке сумма 0 — выборка исключается из ratio и печатается `valid_boot`);
  - `accepted_recovered` (без дублей по `verifier.different`);
  - `full_frac` (доля полных `accepted / 8`), `pair_rate`, `triple_rate`;
  - `duplicates`, `budget` (`sum(len(mask))`, обязан совпадать во всех 4 ветвях);
  - `changedWalls`, `otherWalls`, `changedAxes`, `otherAxes`, `unmasked_edits`, `frozenChanges`;
  - 95% CI `[lo, hi]`, `wins / losses / ties` и двусторонний sign-test `p`.
- **Все отказы и все 48 записей домов сохраняются без пропусков.**

## 6. Ресурсы, воспроизводимость и схемы JSON

- Окружение: `/root/dev/gen-facade/.venv/bin/python3`, строго 1 поток:
  `OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 torch.set_num_threads(1)`.
- Свободный диск ~3 GB: сохраняем только компактный чекпойнт `cegar_model.pt` (~0.55 MB), манифесты, `raw.json` (без лишнего дублирования исходных датасетов) и `summary.json`.
- До экспериментальных прогонов фиксируется `outputs/gf863/cegar/code_and_inputs.sha256` (все `tools/hybrid/gf863/cegar/*.py`, `docs/hybrid/gf863/cegar.md`, `outputs/gf863/protocol.sha256`, `outputs/gf862/models/multi.pt`, `outputs/gf862/data/base.json`, `outputs/gf862/data/adapt.json`).

### Схема `outputs/gf863/cegar/raw.json` (для независимого пересчёта Neon)
```json
{
  "schema": "gf863-cegar-raw-v1",
  "protocol_sha256": "...",
  "model_sha256": "...",
  "blind_identity_vs_gf862": { "houses_checked": 48, "attempts": 219, "blind_raw_full": 109, "exact_match": true },
  "timing_seconds": { "train": 0.0, "eval_total": 0.0, "per_arm": {} },
  "houses": [
    {
      "index": 0,
      "id": "...",
      "seed": 862400,
      "ids": [1, 3],
      "causes": [[...], ...],
      "parents": [{ "tokens": [...], "walls": [...], "metrics": {...} }],
      "portfolio": [...],
      "arms": {
        "blind|logit_bias|trained_cegar|trained_zero_ablation": {
          "seconds": 0.0,
          "full": 0,
          "portfolio": [...],
          "frozenChanges": 0,
          "edits": [
            {
              "index": 1,
              "mask": [...],
              "counterexample": [[...14 floats...]],
              "child": { "tokens": [...], "walls": [...], "metrics": {...} },
              "duplicate": false,
              "unmaskedEdits": 0,
              "otherWalls": 0,
              "changedWalls": 0,
              "otherAxes": 0,
              "changedAxes": 0
            }
          ]
        }
      }
    }
  ]
}
```

### Схема `outputs/gf863/cegar/summary.json`
```json
{
  "schema": "gf863-cegar-summary-v1",
  "protocol_sha256": "...",
  "train_manifest_sha256": "...",
  "model_sha256": "...",
  "blind_identity_vs_gf862": {},
  "bootstrap_seed": 863,
  "bootstrap_samples": 10000,
  "arms": { "blind|logit_bias|trained_cegar|trained_zero_ablation": { "counts": {}, "means": {}, "rows": [] } },
  "comparisons": { "logit_bias-blind|trained_cegar-blind|trained_cegar-trained_zero_ablation|trained_cegar-logit_bias": { "repair_rate_ratio": {}, "raw_repaired_per_house": {}, "full_frac": {}, "pair_rate": {}, "triple_rate": {} } }
}
```
