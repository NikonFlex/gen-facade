### Ночная проверка 1/14 · `gf#783` (только новый корпус)

Переход на новый контур ([README.md](file:///root/dev/gen-facade-hybrid/docs/hybrid/README.md), [new-data.md](file:///root/dev/gen-facade-hybrid/docs/hybrid/new-data.md), [field-viewer.tsv](file:///root/dev/gen-facade-hybrid/docs/hybrid/field-viewer.tsv)) оформлен чисто. Рекурсивное извлечение `components` через `envelope()` в [extract.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/extract.py#L42-L59) сняло все ошибки геометрии стен (`Lindehof`: 0 ошибок на 44 стенах; `Hulstveld`: 0 ошибок на 30 стенах). Замечания ниже.

---

### Major

1. **Помещения (`IfcSpace`) в обеих моделях Field-Viewer непригодны для автопривязки к окнам**
   - В `tmp/hybrid/fresh/Lindehof.json` `IfcSpace: 0`.
   - В `tmp/hybrid/fresh/Hulstveld.json` есть 17 `IfcSpace` (`Inkomhal`, `Woonkamer`, `Keuken`, …), но **у всех 17 `source_geometry='absent'` (`no representation`) и `boundaries=0`** (`BoundedBy` пуст).
   - **Следствие:** пункт из [new-data.md](file:///root/dev/gen-facade-hybrid/docs/hybrid/new-data.md#L15) закрывается отрицательно — привязку окон к комнатам из этих двух IFC автоматически не извлечь; для уровня C нужны другие источники.

2. **Ложные `conflict` в `storey_status()` из-за вспомогательных уровней крыши ([extract.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/extract.py#L30-L39))**
   - `high = min(z for z in levels.values() if z > low)` использует ближайший верхний `IfcBuildingStorey` как потолок этажа.
   - **Пример:** в `Lindehof` `levels = {'36': 0, '40': 2900, '45': 5800, '50': 6800}` — уровень `50` (крыша) всего на 1000 мм выше `45`, поэтому обычные фронтонные окна `W-305.R1`/`W-306.R1` (`level=45`, `z=6910..8090`) помечены как `conflict`. В `Hulstveld` аналогично уровень `55` (+600 мм над `50`) смешивает 2 фронтонных окна `MW-303/304` с реальным багом контейнера у окон `3730`/`4635` (`level=41`, `z=3710..4490`). Нужно различать «выше следующего жилого этажа» и «выше вспомогательного/кровельного уровня».

3. **Права на `tmp/hybrid/fresh/bc.pdf` (12 МБ) не проверены и не внесены в реестр**
   - В [datasets.md](file:///root/dev/gen-facade-hybrid/docs/ijs/datasets.md#L60) каталог Британской Колумбии ранее был исключён, т.к. выдача проектных материалов требует принятия отдельных условий. До любого извлечения геометрии из `bc.pdf` необходимо зафиксировать его права, лицензию и статус в [new-data.md](file:///root/dev/gen-facade-hybrid/docs/hybrid/new-data.md).

---

### Minor

1. **Мировой AABB стен в [extract.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/extract.py#L69-L70):** для повёрнутых граней (например, эркерных стен `ER-01/02` в `Hulstveld`) ограничивающий параллелепипед `bounds` не задаёт длину стены и внешнюю нормаль — для построения развёртки стен понадобятся локальные оси/`ObjectPlacement`.
2. **Фиксация F1:** `tmp/hybrid/fresh/ifc.log` пуст (0 байт), а итоги извлечения `Lindehof.json` / `Hulstveld.json` (0 ошибок стен, 0 геометрий `IfcSpace`) ещё не записаны в [new-data.md](file:///root/dev/gen-facade-hybrid/docs/hybrid/new-data.md).
