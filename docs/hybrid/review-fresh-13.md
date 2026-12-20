Независимое ревью F5 (только новые данные, диагностический вывод).

### Critical
1. **`lev2 blind` `oracle mask50 = 0.000` при `oracle x50 = 0.667` — это потолок фиксированного формата предложений, а не провал расстановки по X.**
   В `generate.py:free()` генератор предлагает только `1.2×1.2` (`sill=0.9`) и `1.8×1.2`, тогда как окна `lev2` — `0.9×2.1` (`sill=0.5`). Даже при идеальном совмещении `IoU(1.2×1.2, 0.9×2.1) = 1.08 / 2.25 = 0.480 < 0.50`, поэтому `mask50` математически обречён быть `0.0`. На `lev3` (`0.9×2.0`) потолок равен ровно `1.08 / 2.16 = 0.500` — на самой границе порога (`oracle mask50 = 0.667`, `mask75 = 0.0`). При этом в [anchors.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/anchors.py#L9-L12) функция `max_iou(box, target)` написана, но **нигде не вызывается** (ни в `anchors.py`, ни в [compare.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/compare.py)). Без явного отчёта `max_iou` рядом с `oracle mask50` потолок выглядит как ошибка геометрии расстановки, хотя это артефакт высоты `1.2 м`.

### Major
1. **Несравнимые знаменатели у `mean_mm` и `f50/f75` при `refused_rows > 0`.**
   В [anchors.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/anchors.py#L15-L19) отклоняется вся строка целиком (`boxes=[] if flags else raw`), но `mae_mm` в `measure.py` считается по `raw`, а `f50/f75` — по `boxes`. Поэтому в [hints.json](file:///root/dev/gen-facade-hybrid/tmp/hybrid/fresh/hints.json#L295-L316) на `skr-glazed` у `lower` (`refused_rows=40`, `kept=396/506`, `f50=0.636`) и `higher` (`refused_rows=0`, `kept=506/506`, `f50=0.676`) абсолютно одинаковый `mean_mm = 327.0 мм` (симметрия `(i, j) ↔ (j, i)` по `raw`). Смешивать `mean_mm` (по неотфильтрованным `raw`) и `f50` (с обнулением отклонённых строк) в одной таблице нельзя без явной оговорки или отдельного `mae_kept_mm`.
2. **Подсказка `copy` тривиально идеальна на однородных домах и проигрывает без-подсказочным базовым на разнородных.**
   - На `lev2` и `lev3` `copy` даёт `0.0 мм / f75=1.000` только потому, что все 10 / 5 окон имеют одинаковые `(sill=500, h=2100/2000)` — копирование любого окна в остальные является тождеством с нулевой дисперсией, а не проверкой переноса.
   - На домах с разными отметками `copy` **хуже** базовых правил без подсказки ([hints.json](file:///root/dev/gen-facade-hybrid/tmp/hybrid/fresh/hints.json)):
     - `kit`: `copy` `81.8 мм` (`max 155.0`, `f75 0.800`) хуже `proportional` (`56.6 мм`, `f75 0.818`);
     - `kit-glazed`: `copy` `169.1 мм` (`max 605.7` при подсказке `31079` / `Terrassentuer`) хуже `proportional` (`100.2 мм`) и `fixed` (`149.0 мм`);
     - `skr`: `copy` `107.8 мм` (`max 482.8`, `E1.2`, `f50 0.801`) хуже `fixed` (`73.6 мм`, `f50 0.895`);
     - `skr-glazed`: `copy` `214.7 мм` (`worst_hint=W2.2`, **8 отклонённых строк**, `sill=-0.074`) хуже `fixed` (`140.0 мм`, `0` отказов).
   - Вывод диагностики: перенос одной отметки на весь дом работает только при однородном поясе окон; как только в контур попадают разные этажи/типы проёмов или остеклённые двери (`-glazed`), безусловный `copy` ломается сильнее эвристик.
3. **Не выполнены две проверки, заявленные в протоколе.**
   - В [new-data.md](file:///root/dev/gen-facade-hybrid/docs/hybrid/new-data.md#L207) заявлен «контрпример к переносу отметок с одной стороны на весь дом, если высоты различаются», но [anchors.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/anchors.py#L57-L69) смешивает все leave-one-out пары в одно среднее без разбивки `та же сторона / тот же этаж` vs `другая сторона / другой этаж`.
   - В отличие от `measure.py`, `anchors.py` не делает контрольный прогон `without_disputed` для `skr` (`N2.1` участвует и как подсказка, и как цель; в `skr-glazed higher` именно `N2.1` стал `worst_hint`).

### Minor
1. **Неявное совпадение порядка в `omit()`** ([anchors.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/anchors.py#L32-L46)): `omit(rows, ri, wi)` удаляет `windows[wi]` по индексу отсортированного `targets[ri]` без проверки, что `rows[ri]['windows'][wi]` соответствует `hint` по `offset`/`id` (при рассинхронизации сортировки тихо выбросит чужое окно).
2. **`worst_hint` при равенстве максимумов** ([anchors.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/anchors.py#L64)): `errors.index(max(errors))` возвращает только первое окно списка (`W06`/`W101`), что создаёт видимость «особо плохой» подсказки на однородных `lev2`/`lev3`, где все окна равны.
3. **`lev_cases.py` и `compare.py`**: в [lev_cases.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/lev_cases.py#L17) сохранена известная асимметрия ширины (`lev2` — `unit`, `lev3` — `gap`, +20 мм на дверях). В [compare.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/compare.py#L92-L104) утечки подсказки в `truth` нет (`o != hint` исключает её корректно).
