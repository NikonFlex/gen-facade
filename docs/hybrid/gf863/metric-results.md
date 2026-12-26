# gf#863 · Блок 1: Результаты FGW-метрики сходства домов

> Замороженный протокол `docs/hybrid/gf863/metric.md`, `fgw.py`, `baselines.py`, `perturb.py` и `run.py` **не изменялись** после запуска.
> Дополнительный исправленный срез без `clip` выполнен отдельно по `docs/hybrid/gf863/metric-corrected-protocol.md` (`corrected.py`).

## 1. Основной прогон (`outputs/gf863/metric/summary.json`, `raw.json`)

- **Выборка**: `67 manual/train + 100 BuildingNet/train` (через `roundtrip.py` split header gate, `0` отказов, `4` пустых дома в BuildingNet, `0` чтений `Split.TEST`/`Split.VAL`).
- **Параметры FGW**: `α = 0.5`, `wall_mass_share = 0.25`, `window_mass_share = 0.75`, `sinkhorn_eps = 0.003`, `R = 256`, `K = 25`, `SEED = 8631`, bootstrap `10 000` (`default_rng(863)`).
- **Численные свойства (167 реальных домов)**:
  - `self_fgw`: median `7.26e-6`, mean `5.88e-5`, max `1.16e-3`.
  - `self_marginal_err`: median `1.39e-17`, mean `3.85e-17`, max `9.71e-16`.
  - `cyclic_shift_max` (все сдвиги `0..W−1`): median `7.26e-6`, mean `5.88e-5`, max `1.16e-3` (совпадает с `self_fgw` до погрешности решателя).
  - `symmetry_diff` (`n = 25` пар): median `8.33e-17`, mean `1.07e-16`, max `6.94e-16`.
  - `timing_ms` (`n = 25` пар): median `17.09 мс`, p25 `11.71 мс`, p75 `27.32 мс`, max `62.82 мс` (на toy `asym↔asym`: `p50 = 5.59 мс`).
  - `noise_2cm_ratio` (исходный прогон с `clip`): median `0.000564` (`0.056%`), max `0.02854` (`2.85%`).
- **Вложенное удаление окон `0..100%` (`163/167` непустых)**:
  - `fgw_full_deletion_positive`: **`163/163`**.
  - `svd_zero_at_100pct`: **`163/163`** (вырождение `SVD-2026` к `0.0000` на пустом доме; `svd_raw` Spearman mean `−0.9352`, median `−0.9886`).
  - **Честно зафиксированное опровержение строгой монотонности при фиксированной массе `0.25/0.75`**: `fgw_monotonic_decreases_houses = 85/163` (`131` шаг; manual `39/67`, BuildingNet `46/96`). Причина — при фиксированном `WINDOW_MASS_SHARE = 0.75` для любого `M > 0` удаление окна перераспределяет его массу на оставшиеся окна.
  - Spearman при удалении (`n = 163`): `fgw` mean `0.9653` (median `0.9816`), `svd_abs_diff` `0.8959` (`0.9793`), `window_count_diff` `0.9938` (`0.9977`), `glazing_ratio_diff` `0.9938` (`0.9977`), `raster_l1` `0.9938` (`0.9977`).
- **4 семейства поломок (исходный прогон, `n = 163/167` кроме `room_use_swap`)**:
  - `axis_jitter`: `fgw` `0.9979` vs `svd_abs_diff` `0.6285` (`Δ=+0.3693`, CI `[+0.3156, +0.4232]`, `128W/0L/35T`), `window_count_diff` `0.0`, `glazing_ratio_diff` `0.0`, `raster_l1` `0.9992` (`Δ=−0.0013`, CI `[−0.0042, +0.0003]`, `1W/1L/161T`).
  - `horizon_break` (с `clip`): `fgw` `0.9717` (`4` константных) vs `svd_abs_diff` `0.7023` (`Δ=+0.2694`, CI `[+0.1958, +0.3478]`, `94W/0L/69T`), `window_count_diff` `0.0`, `glazing_ratio_diff` `0.0`, `raster_l1` `0.9675` (`Δ=+0.0042`, CI `[+0.0022, +0.0065]`, `22W/0L/141T`).
  - `rhythm_break`: `fgw` `0.9961` vs `svd_abs_diff` `0.4628` (`Δ=+0.5333`, CI `[+0.4866, +0.5807]`, `162W/0L/1T`), `window_count_diff` `0.0`, `glazing_ratio_diff` `0.0`, `raster_l1` `0.9044` (`Δ=+0.0917`, CI `[+0.0670, +0.1187]`, `78W/0L/85T`); `svd_raw` mean `−0.2901`.
  - `room_use_swap` (`living ↔ bath`) на реальных `manual + BuildingNet`: **`available = 0/167`** (метки комнат отсутствуют, не выдумывались).
- **Дополнительный срез `fresh_swap_supplement` (`n = 24` размеченных `fresh` из `outputs/gf862/data/base.json` через `targets.py`, не смешивается с реальными)**:
  - `room_use_swap`: `fgw` mean **`0.8807`** (median `0.8783`, `0` константных, `24` с `ties`); **все 4 бейзлайна** (`svd_abs_diff`, `window_count_diff`, `glazing_ratio_diff`, `raster_l1`) = **`0.0000`** (`24W/0L/0T` против каждого).

## 2. Дополнительный исправленный срез без `clip` (`outputs/gf863/metric/corrected_summary.json`)

Исправлена ошибка `clip` к условным `3.0 м` в шуме и дрейфе верха; добавлены уточнённые срезы реальных двухэтажных осей и ритма `3+` на стене и этаже. Файлы `fgw.py` и `raw.json` не менялись.

- **`disk_noise_2cm` (равномерный евклидов диск `R = 0.02 м`, без `clip`, `n = 163`)**:
  - `fgw` noise: median `0.000182`, mean `0.000204`, max `0.001338`.
  - `noise / full_deletion_fgw`: median **`0.000382` (`0.038%` ≪ `5%`)**, max **`0.002948` (`0.295%`)** (в 10× ниже максимума `2.85%` в прогоне с `clip`).
- **`horizon_break_noclip` (`n = 163/167`)**:
  - `horizon_level0_fgw_max = 0.001157` (совпадает с `self_fgw` max — сдвиг `0` при уровне `0`).
  - `fgw` mean **`0.9877`** (median `1.0`, `2` константных) vs `svd_abs_diff` `0.9376` (`Δ=+0.0501`, CI `[+0.0244, +0.0787]`, `49W/2L/112T`), `window_count_diff` `0.0`, `glazing_ratio_diff` `0.0`, `raster_l1` `0.9997` (`Δ=−0.0120`, CI `[−0.0304, +0.0003]`, `2W/2L/159T`).
- **`axis_jitter_aligned` (реальные пары двух этажей `|cx_u − cx_l| ≤ 0.15 м`, сдвиг верхнего окна, `n = 38/167`)**:
  - `fgw` mean **`0.9985`** (median `1.0`, `0` константных, `0` ties) vs `svd_abs_diff` `0.9428` (`Δ=+0.0557`, CI `[+0.0139, +0.1128]`, `11W/0L/27T`), `window_count_diff` `0.0`, `glazing_ratio_diff` `0.0`, `raster_l1` `0.9910` (`Δ=+0.0075`, CI `[+0.0011, +0.0181]`, `6W/0L/32T`).
- **`rhythm_break_3plus` (только `(wall, floor)` с `≥ 3` окнами, `n = 117/167`)**:
  - `fgw` mean **`0.9849`** (median `1.0`, `0` константных, `0` ties) vs `svd_abs_diff` `0.5044` (`Δ=+0.4804`, CI `[+0.4188, +0.5425]`, `114W/3L/0T`), `window_count_diff` `0.0`, `glazing_ratio_diff` `0.0`, `raster_l1` `0.7547` (`Δ=+0.2302`, CI `[+0.1847, +0.2791]`, `92W/2L/23T`); `svd_raw` mean `−0.3355`.

## 3. Ограничения и вырождения

1. **Опровергнута строгая монотонность `FGW` при частичном удалении окон (`85/163` домов)** из-за фиксированного `WINDOW_MASS_SHARE = 0.75` до полного удаления `M = 0`.
2. **Неточная сходимость `self_fgw` (max `1.16e-3`, median `7.26e-6`)** обусловлена энтропийным Sinkhorn (`ε = 0.003`) и конечным числом итераций Frank–Wolfe (`12`).
3. **Разметка комнат `living ↔ bath`** отсутствует в `manual/train` и `BuildingNet/train` (`0/167`), проверена только на отдельном синтетическом срезе `fresh train` (`n = 24`).
4. **Скорость** на реальных многостенных домах `BuildingNet`: median `17.1 мс` (выше ориентира `10 мс`, на toy `5.6 мс`).
5. **Объём артефактов**: `4.6 МБ` в `outputs/gf863/metric/`.

## 4. SHA-256 и проверки

| Артефакт | SHA-256 |
|---|---|
| `outputs/gf863/metric/manifest.sha256` | `f62798024801034a78cac834600ade514bcd95f2e7cd40d11e8bd161d98ef70d` |
| `outputs/gf863/metric/raw.json` | `45febfcbddc46872670846726e66c6795c9cb26a841c5cc6e4e1da75795cdfca` |
| `outputs/gf863/metric/summary.json` | `6e76cc5aa3a618e0a211eee362420c8735eba319ae8990e9d0c118a9bae0e01f` |
| `outputs/gf863/metric/corrected-manifest.sha256` | `00a073b321837e2f8fd68d942ecc3435bd9046ddc7da164239306a745eeec46d` |
| `outputs/gf863/metric/corrected_raw.json` | `1b7a28258a64dec09fcc71074c91773a46b93672a5b9750c8a6f88b214adbe5a` |
| `outputs/gf863/metric/corrected_summary.json` | `3ecec365b8712a6af43de7252d030cda9982086767d3e422a85221146aff552b` |
| `outputs/gf863/metric/orig_replay_deltas.json` | `ea3d5cddc53a55bbc52eb1f019ab638888c1f2100caaed1965ed52a2f675d544` |

Тесты и проверки:
- `ruff format --check` / `ruff check` — чисто на всех файлах `tools/hybrid/gf863/metric/*.py` и `tests/test_gf863_metric*.py`.
- `pytest tests/test_gf863_metric.py -v` — `5 passed`.
- `pytest tests/test_gf863_metric_corrected.py -v` — `4 passed`.
- `pytest tests/unit/test_code_rules.py` — `6 passed` (основные) + `2 passed` (`corrected`).
