### Вердикт по F4c ([trim.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/trim.py), [trim_scores.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/trim_scores.py), [trim-scores.log](file:///root/dev/gen-facade-hybrid/tmp/hybrid/fresh/trim-scores.log))

Старые данные не открывались. ДП `profiles()`, контроль сохранения числа окон в `preserve` (`delta == 0` ассертом в `trim_scores.py:56`), проверка `pool_sha` и сверка базы с F4b корректны. **Главный вывод подтверждён:** наивное требование 100% ставней без сохранения числа окон (`naive`) действительно «чинит» оформление **удалением 1–9 окон** (`kit linear_0.2`: −2 окна, F1 падает `0,308 → 0,167`; `skr glazing_0.2`: −8 окон; `skr-glazed glazing_0.2`: −9 окон). Но найдены **2 бага в флагах `refused` / `restrict`**.

---

### Major

1. **Баг в `restrict()` для `naive`: `not None` пропускает пустой ряд ([trim.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/trim.py#L53), [L72-L73](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/trim.py#L72-L73))**
   - Для пустого ряда (`active == 0`) `profiles()` ставит `refused = None`. В `restrict()` условие `if not preserve: return [not v['refused'] for v in variants]` оценивает `not None` как **`True`**, разрешая `empty` как «успешно оформленный» вариант (вразрез с правилом в [new-data.md](file:///root/dev/gen-facade-hybrid/docs/hybrid/new-data.md#L141): *«Не считать пустой ряд успехом оформления»*). То, что `empty_gain == 0` в `trim-scores.log`, держится только на штрафе `price` из F4b, а не на запрете.
   - **Исправление:** `v['refused'] is False or (v['refused'] is None and variants[ref]['n'] == 0)`.

2. **Баг флага `refused` в режиме `flat` ([trim.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/trim.py#L53))**
   - `refused = counts['wide'] < active` проверяет наличие `wide` даже при `kinds=('flat',)`, поэтому в `trim-scores.json` для `flat` **все применимые ряды помечены `refused`** (`kit original['flat']`: `flat=9/9, bare=0, refused=4/4`; `kit given['flat']`: `flat=11/11, bare=0, refused=6/6`).
   - **Исправление:** `counts[kinds[0]] < active` (для `flat` — `counts['flat'] < active`, для `wide`/`mixed` — `counts['wide'] < active`).

---

### Подтверждение оценок и интерпретация

- **Контроль числа окон (`preserve`) подтверждён:** в **14 из 16** прогонов `preserve` совпал с `base` (в пуле почти нет альтернатив с тем же `n` и лучшими ставнями). Только на `skr` и `skr-glazed` при `glazing_0.0` `preserve` заменил широкие окна (`1,8 → 1,2`) на той же плотности, добавив **+2 окна со ставнями** (`wide: 22→24` и `21→23`, F1 `0,311→0,356` и `0,109→0,145`).
- **Допустимость и `bare` на окнах в пол (Minor):** `bare=1` в `kit-glazed`/`skr` и `bare=5` в `skr-glazed` вызваны не теснотой простенков, а вычитанием нижнего наличника `sill - 0.08 < 0` в [trim.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/trim.py#L16) у остеклённых дверей и `E1.2` (`sill ≤ 0,028 м`). Это корректное геометрическое ограничение, но в отчёте стоит явно отделять **нижний конфликт с полом** от **бокового конфликта ставней в простенке**.
- **Неприменимость круглых окон:** в `kit original` 2 круглых окна корректно учтены как `na=2`, а в `kit given` `na=0` (поскольку форма не передаётся на вход генератора) — соответствует протоколу.
