### Вердикт по новой ветке (`concepts`, `volume`, `skr`, `rebuild`)

Оба вывода **подтверждены фактами**, код [concepts.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/concepts.py), [volume.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/volume.py), [skr.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/skr.py) и [rebuild.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/rebuild.py) корректен и честен в диагностических флагах, старые данные не затронуты. Ниже — точная проверка и границы, по которым выводы можно оспорить.

---

### 1. Проверка расхождения 324 мм на `N2.1` (разрез A–A vs фасад SKR)

- **Факт подтверждён визуально и численно** по [observations.json](file:///root/dev/gen-facade-hybrid/tmp/hybrid/fresh/skr/observations.json#L411-L443), [skr.json](file:///root/dev/gen-facade-hybrid/tmp/hybrid/fresh/viewer/skr.json), [N.png](file:///root/dev/gen-facade-hybrid/tmp/hybrid/fresh/viewer/N.png) и [section.png](file:///root/dev/gen-facade-hybrid/tmp/hybrid/fresh/viewer/section.png):
  - На северном фасаде (`N.png`) `N2.1` нарисовано узкой полосой (`sill=1526 мм`, `top=2087 мм`, высота видимой рамы **561 мм**).
  - В разрезе A–A (`section.png`, левая стена 2-го этажа `+35.7`) проём `N2.1` начинается сразу выше перил `1100 мм` (`1202..2112 мм`, высота **910 мм**).
  - Ошибки стороны или окна нет: справа в разрезе `S2.3` лежит ниже перил (`902..2112 мм`), а верх всех 4 окон разреза (`N1.1`, `S1.3`, `S2.3`, `N2.1`) совпадает с фасадом на **−23,3…−27,5 мм**.
- **Уточнение (Minor — как уточнить формулировку, чтобы не подставиться под возражение):**
  - На трёх остальных окнах разреза (`N1.1`, `S1.3`, `S2.3`) нижняя грань видимой рамы фасада стабильно выше проёма разреза на **+23,3 мм** (толщина коробки/откоса ~24 мм).
  - Поэтому **323,8 мм** — это сумма **~300 мм реального расхождения между чертежами фасада и разреза** + **~23,3 мм конструктивной разницы рама/проём**. В тексте лучше так и указывать: «324 мм по контурам рама/проём (~300 мм чистого расхождения чертежей после вычета стабильного сдвига ~24 мм)».

---

### 2. Проверка 434 кандидатов 20Vision ([audit.jsonl](file:///root/dev/gen-facade-hybrid/tmp/hybrid/fresh/audit.jsonl))

- **Счёт подтверждён:** из 503 записей 435 получили `stratum='candidate'`, минус 1 с `overlap_x` = **434** (`1 эт.: 296`, `2 эт.: 135`, `3 эт.: 3`). Двусторонняя `bijection` по трём линиям `A-GLAZ` (включая `patio_door`) в [concepts.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/concepts.py#L38-L55) пройдена на всех 503 планах (`0` пропусков/лишних/неоднозначных).
- **Major — чем можно опровергнуть трактовку «434 дома ИЖС»:**
  1. **Один AI-генератор и нет дедупликации семейств:** все 434 плана — это **1 источник (`20Vision GmbH`)** без кластеризации близких вариантов (например, среди 434 есть группы по 4–5 проектов с одинаковой сигнатурой `(levels, walls, rooms, windows)`).
  2. **Пограничные типологии внутри 434:** текстовый фильтр [concepts.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/concepts.py#L67-L74) пропускает ~112 `barndominium` (включая `with-shop`), `tiny-house` (`16x40`), `cabin` (`16x32`, `20x30`), `cabin-with-loft` — статус «кандидаты, факт ИЖС не установлен» в [new-data.md](file:///root/dev/gen-facade-hybrid/docs/hybrid/new-data.md#L40) честный, но для любого количественного анализа их придётся отделить.
  3. **Нет независимой вертикали и нет лицензии на обучение:** биекция `A-GLAZ` проверяет только внутренний экспорт 2D-плана JSON↔DXF, а вертикаль и крыша остаются неподтверждёнными.

---

### Minor (по SKR и 3D-сборке)

1. В [rebuild.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/rebuild.py#L30) толщина межэтажного перекрытия 300 мм (`2600 + 300 = 2900` на `section.png`) не выделена отдельным телом (внешняя оболочка стыкуется вплотную, что для наружного вида нормально), но для `W2.2` (`frame[2] = -74 мм`, флаг `floor`) отсечение `sill = max(0, sill)` скрывает исходный выход рамы ниже пола, если смотреть только на `pos/size` без `observation`.
2. В [observations.json](file:///root/dev/gen-facade-hybrid/tmp/hybrid/fresh/skr/observations.json) у 17 из 25 проёмов есть флаг `axis` (до ±61,5 мм на `W2.1/W2.3`) и у 4 флаг `width` (до −107,9 мм на `E2.1/E2.3` из-за косого откоса 2-го этажа) — фиксировать явно, что в 3D-модели `rebuild.py` взяты `offset/width` **из плана**, а `sill/height` **с фасада**.
