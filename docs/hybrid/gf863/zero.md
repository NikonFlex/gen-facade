# gf#863 · Разведочная абляция `pure_zero`: обучение и инференс с `cvec = 0`

Статус: **РАЗВЕДОЧНАЯ АБЛЯЦИЯ** *(выполняется ПОСЛЕ получения основных результатов Блока 4: `blind=109/219`, `logit_bias=126/219`, `trained_cegar=148/219`, `trained_zero_ablation=152/219`)*.  
Зона: `tools/hybrid/gf863/zero/`, `tests/test_gf863_zero.py`, `docs/hybrid/gf863/zero.md`, `outputs/gf863/zero/`. Старые файлы и манифесты **не изменяются**.

## 1. Цель

Отделить эффект **самого inpainting-дообучения** (`multi.pt` → `ResPlan/train + base/train`, `1374` пары) от возможной скрытой роли градиентов через `cegar_proj` во время обучения `trained_cegar`.

## 2. Метод (максимальное переиспользование без копипасты)

- В изолированном процессе `tools/hybrid/gf863/zero/run_zero.py` метод `CegarNetwork.forward` оборачивается так, что аргумент `cegar` **всегда заменяется на нули** (`zeros_like(cegar)`), как на всех 16 эпохах обучения, так и на инференсе.
- Обучение вызывается напрямую через `tools.hybrid.gf863.cegar.train.train_cegar(out_dir=outputs/gf863/zero)`:
  - тот же `TRAIN_SEED = 863401`, те же `1374` пар (`414` `ResPlan/train` + `960` `base/train`), те же батчи (`32`), `AdamW(lr=5e-4 / 2e-3, wd=1e-2)`, `CosineAnnealingLR`, `16` эпох, 1 поток CPU;
  - `ResPlan/val` и `Split.TEST` до заморозки весов **не читаются**;
  - проверка идентичности данных: `zero/train_manifest.json` SHA обязан побайтно совпасть с `cegar/train_manifest.json` (`bf6dd931…`);
  - проверка нулевого входа: `count_nonzero(cegar_proj.weight) == 0` после всех 16 эпох.
- Одна оценка на тех же **`48 ResPlan/val` / `219` отказах** (`resval.json` + `extra/natural`, те же маски `cause`, семена `862400 + i`, бюджет `1238`, правило дублей `verifier.different`) через `cegar.run._run_arm_on_house`.

## 3. Сравнения и статистика (`10 000` bootstrap, `default_rng(863)`, по всем 48 домам)

Сравниваем `pure_zero` с замороженными `trained_cegar` (`148/219`) и `trained_zero_ablation` (`152/219`):
1. `pooled_rate_diff`: разность долей **`sum(a_acc_boot) / sum(att_boot) − sum(b_acc_boot) / sum(att_boot)`** (знаменатель — сумма отказов на выбранных домах, выборки с `sum(att_boot) == 0` исключаются с указанием `valid_boot`).
2. `accepted_repair_rate_ratio`: отношение сумм `sum(a_acc_boot) / sum(b_acc_boot)`.
3. `accepted_recovered` по домам, `W/L/T`, sign-test `p`, `triple_rate`, `full_frac`, `duplicates`, `budget=1238`, локальность (`changedWalls=0`, `changedAxes=0`, `unmaskedEdits=0`, `frozenChanges=0`).

## 4. Ограничения и интерпретация

Поскольку это разведочная абляция после открытия основных чисел `gf#863`, выводы имеют диагностический характер (проверка вклада градиентов `cegar_proj`). Любое различие между `pure_zero` и `trained_zero_ablation` показывает косвенный эффект регуляризации/обновления весов `base` при ненулевом `cegar` в `train`.
