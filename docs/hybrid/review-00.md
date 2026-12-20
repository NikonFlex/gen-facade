### Вердикт по постановке gf#783

Постановка согласована с [gf-0783.md](file:///root/dev/gen-facade-hybrid/docs/tasks/gf-0783.md), [findings.md](file:///root/dev/gen-facade-ijs/docs/ijs/findings.md) и [experiments.md](file:///root/dev/gen-facade-methods/docs/generation-study/experiments.md), но **до запуска E1/E2 требуется закрыть 2 критических риска в протоколе** (вырождение/утечка высот в E1 и утечка на `dev82`).

---

### Critical

1. **Вырождение режимов и риск утечки целевых высот в E1**
   - На окнах одинаковой высоты режимы «общий верх / центр / низ» геометрически совпадают ([experiments.md](file:///root/dev/gen-facade-methods/docs/generation-study/experiments.md#L64)), а передача истинных высот или их разницы на вход — прямая утечка цели ([experiments.md](file:///root/dev/gen-facade-methods/docs/generation-study/experiments.md#L83)).
   - **Требуется в протоколе E1:** (а) явно зафиксировать источник высоты каждого окна строго из разрешённого входа (ширина/этаж/контекст или словарь форматов), отделив его от оракульного потолка по GT; (б) уравнять якорную привязку линии (иначе сравнение правил выравнивания смешается со смещением средней высоты `y`); (в) считать результаты отдельно на всех окнах и отдельно на рядах/парах **с разными высотами** ([findings.md](file:///root/dev/gen-facade-ijs/docs/ijs/findings.md#L11), [experiments.md](file:///root/dev/gen-facade-methods/docs/generation-study/experiments.md#L83)).

2. **Контаминация `dev82` и риск утечки между близкими проектами**
   - На `dev82` уже принимались проектные решения и диагностировались эвристики ([experiments.md](file:///root/dev/gen-facade-methods/docs/generation-study/experiments.md#L19-L21), [L89](file:///root/dev/gen-facade-methods/docs/generation-study/experiments.md#L89)).
   - **Требуется:** для любых эмпирических статистик, доноров, словарей форматов и ранжировщиков на `dev82` применять **leave-one-family-out** (предварительно сгруппировав копии/зеркала/серии, [findings.md](file:///root/dev/gen-facade-ijs/docs/ijs/findings.md#L20)), а выводы трактовать строго как диагностику на данных разработки, без претензии на независимый тест.

---

### Major

1. **Честное разделение предложения (потолка) и ранжирования в E2 и совместном выборе**
   - Все методы выбора/ранжирования сравнивать на **едином списке кандидатов, одном валидаторе и одном бюджете**; против любых нечётких/архитектурных агрегаторов обязателен контроль **линейного и насыщаемого линейного штрафа** ([experiments.md](file:///root/dev/gen-facade-methods/docs/generation-study/experiments.md#L56), [L80-L82](file:///root/dev/gen-facade-methods/docs/generation-study/experiments.md#L80-L82)), а в E2 — сравнение с простой сеткой ~3 м и исходным порядком ([experiments.md](file:///root/dev/gen-facade-methods/docs/generation-study/experiments.md#L13)).
   - Оракульный потолок F1 считать через взаимно-однозначное сопоставление с учётом лишних окон, а не по сумме лучших IoU ([experiments.md](file:///root/dev/gen-facade-methods/docs/generation-study/experiments.md#L80)).

2. **Жёсткий инвариант заданных проёмов, отказы и учёт потери отделки**
   - В E1 проверять точное сохранение `X` и ширины: рост F1 не компенсирует сдвиг или удаление заданного проёма ([experiments.md](file:///root/dev/gen-facade-methods/docs/generation-study/experiments.md#L44), [L93](file:///root/dev/gen-facade-methods/docs/generation-study/experiments.md#L93)).
   - Фиксировать геометрическую достижимость вариантов, долю отказов и случаи единственного решения ([findings.md](file:///root/dev/gen-facade-ijs/docs/ijs/findings.md#L12)); в совместном выборе с оформлением учитывать потерю/замену деталей, иначе отключение отделки становится тривиально выгодным ([experiments.md](file:///root/dev/gen-facade-methods/docs/generation-study/experiments.md#L23)).

3. **Границы применимости `dev82` для контекстных и совместных критериев**
   - Не выводить «улицу»/роль входа из самой оцениваемой двери ([findings.md](file:///root/dev/gen-facade-ijs/docs/ijs/findings.md#L13)). При отсутствии в `dev82` ID комнат (для связи через угол), границ крыльев или данных участка переносить проверку таких механизмов в контролируемые синтетические пробы и явно фиксировать долю непроверяемых на `dev82` гипотез ([findings.md](file:///root/dev/gen-facade-ijs/docs/ijs/findings.md#L24), [gf-0783.md](file:///root/dev/gen-facade-hybrid/docs/tasks/gf-0783.md#L28)).

4. **Метрики геометрии и прозрачность привязки**
   - В E1 помимо F1 отчитываться по ошибкам **верха, низа и высоты отдельно в сантиметрах** и отдельно для верхних этажей ([experiments.md](file:///root/dev/gen-facade-methods/docs/generation-study/experiments.md#L21), [L83](file:///root/dev/gen-facade-methods/docs/generation-study/experiments.md#L83)).
   - Сохранять метрики **до и после привязки/валидатора** (учитывая шаг 5 см) и включать отклонённые дома в полный знаменатель ([experiments.md](file:///root/dev/gen-facade-methods/docs/generation-study/experiments.md#L17), [L27](file:///root/dev/gen-facade-methods/docs/generation-study/experiments.md#L27), [L84](file:///root/dev/gen-facade-methods/docs/generation-study/experiments.md#L84)).

---

### Minor

1. **Протокол до запуска и статистика**: [gf-0783.md](file:///root/dev/gen-facade-hybrid/docs/tasks/gf-0783.md#L30) ссылается на `docs/hybrid/README.md`, который ещё не создан. До старта E1 стоит зафиксировать в нём первичный исход, правила tie-breaking, парный блочный бутстрэп по домам/семействам (с пересчётом числителя и знаменателя микро-F1, [experiments.md](file:///root/dev/gen-facade-methods/docs/generation-study/experiments.md#L93)), SHA-256 снимка `dev82`/кешей и базовый «Локальный повтор».
2. **Ограничение единственной разметки в E2**: явно развести в выводах реконструкцию единственного GT (F1), техническую годность (PASS), разнообразие (после округления и канонизации ID) и визуальное сравнение при одинаковом оформлении ([findings.md](file:///root/dev/gen-facade-ijs/docs/ijs/findings.md#L39), [experiments.md](file:///root/dev/gen-facade-methods/docs/generation-study/experiments.md#L91)).
