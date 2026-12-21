# GenFacade 2.0 · применимость 85 вопросов

измерение — 46 · частично — 26 · нужны данные — 13

Измерение означает расчёт на синтетической геометрии. Частично — доступен только указанный признак или параметр. Пробел требует разработки, данные — наблюдений.
Ссылки на параметры ведут к тестам модуля. Тесты не доказывают научные выводы.
Связи карточек взяты из библиотеки. Дополнительный контекст и методы включают ссылки исходных протоколов и материалы для аналогий. [Сверка фрагментов](d98.md) даёт основание для каждого вопроса.
Единицы счёта — вопросы. Связанные работы могут опираться на общие выборки.

[Вопросы](../ijs/criteria.tsv) · [Протоколы](../ijs/routes.tsv) · [Связи с кодом](evidence-status.tsv) · [D66](d66.md) · [D67](d67.md) · [D68](d68.md) · [D69](d69.md) · [D70](d70.md) · [D71](d71.md) · [D72](d72.md) · [D73](d73.md) · [D74](d74.md) · [D75](d75.md) · [D76](d76.md) · [D77](d77.md) · [D78](d78.md) · [D79](d79.md) · [D80](d80.md) · [D81](d81.md) · [D82](d82.md) · [D83](d83.md) · [D84](d84.md) · [D85](d85.md) · [D86](d86.md) · [D87](d87.md) · [D88](d88.md) · [D89](d89.md) · [D90](d90.md) · [D91](d91.md) · [D92](d92.md) · [D93](d93.md) · [D94](d94.md) · [D95](d95.md) · [D96](d96.md) · [D97](d97.md)

Пересборка · `python -m tools.hybrid.fresh.evidence`.

### 01 · Окна соседних этажей

- **измерение** · [composition](../../tools/hybrid/fresh/synth/composition.mjs) · [levels.axes, withDoors](../../tests/synthetic-composition.test.mjs) · [Опыт D67](d67.md) · Ближайшая ось в обе стороны, без взаимно однозначного назначения.
- Условие · Хотя бы по окну на смежных этажах одного крыла. Отметить второй свет
- Маршрут «чертежи» · Сравнить оси смежных этажей в одном крыле, отдельно второй свет.
- Основание вопроса · [README.md](../ijs/README.md#L81)
- Дополнительный контекст · [Источник E1](<https://www.babergh.gov.uk/documents/d/babergh/glemsford-np-design-guidance#page=31>) · DC.04, PDF с. 31, рис. 36 · Вертикальный и горизонтальный ритм связывают с окнами, дверями и стеной.
- Решение для опыта · Допуск осей выбран для опыта.
- Карточки · —
- Связанные работы · [E1](<https://www.babergh.gov.uk/documents/d/babergh/glemsford-np-design-guidance#page=31>) (Руководство), [E2](<https://her.derbyshire.gov.uk/Monument/MDR12323>) (Описание или архив) · Методы · —
- Повторно использовать · — · Сравнить · 02 52 68 69 74

### 02 · Общий верх и низ окон

- **измерение** · [composition](../../tools/hybrid/fresh/synth/composition.mjs) · [alignment.spans](../../tests/synthetic-composition.test.mjs) · [Опыт D67](d67.md) · Равные высоты не различают правила, допуск задан для синтетики.
- Условие · Ряд от двух окон на одном уровне. Сохранить разные высоты и ступени рельефа. Нулевой MAD проверить размахом
- Маршрут «чертежи» · Испытать верх, центр, низ и свободную раскладку, записывать допустимые интервалы.
- Основание вопроса · [field.md](../ijs/field.md#L1)
- Дополнительный контекст · [Источник E1](<https://www.babergh.gov.uk/documents/d/babergh/glemsford-np-design-guidance#page=31>) · DC.04, рис. 36 · На развёртке можно сопоставить уровни проёмов.
- Решение для опыта · Общий верх и низ проверять отдельно.
- Карточки · —
- Связанные работы · [E1](<https://www.babergh.gov.uk/documents/d/babergh/glemsford-np-design-guidance#page=31>) (Руководство) · Методы · —
- Повторно использовать · — · Сравнить · 01 52 78

### 03 · Шаг центров и простенки

- **измерение** · [openings](../../tools/hybrid/fresh/synth/openings.mjs) · [steps, piers, gaps](../../tests/synthetic-openings.test.mjs) · [Опыт D66](d66.md) · Шаг окон через двери, простенки между всеми проёмами.
- Условие · Ряд от трёх окон. Сохранить исходный порядок и ширины
- Маршрут «чертежи» · Сравнить постоянный шаг и простенок при разных ширинах.
- Основание вопроса · [README.md](../ijs/README.md#L83)
- Карточка вопроса · [Источник RY07](<https://repositorio.ensinolusofona.pt/bitstream/10437.1/13580/1/Disserta%C3%A7%C3%A3o%20Mestrado%20MIA%20Rui%20Silva%20RECIL.pdf#page=53>) · PDF с. 53, ritmo vertical regular · Описан регулярный ритм вертикально вытянутых проёмов.
- Решение для опыта · Хранить шаг и чистый простенок раздельно.
- Карточки · [RY07](<https://repositorio.ensinolusofona.pt/bitstream/10437.1/13580/1/Disserta%C3%A7%C3%A3o%20Mestrado%20MIA%20Rui%20Silva%20RECIL.pdf>) (Разделы текста), [E1](<https://www.babergh.gov.uk/documents/d/babergh/glemsford-np-design-guidance#page=31>) (Руководство)
- Связанные работы · — · Методы · —
- Повторно использовать · — · Сравнить · 51 52

### 04 · Зеркальная симметрия

- **измерение** · [composition](../../tools/hybrid/fresh/synth/composition.mjs) · [windowMirror, mirror](../../tests/synthetic-composition.test.mjs) · [Опыт D67](d67.md) · Контур одной стены, без веса материала.
- Условие · Известны главный вид и границы крыльев. Пустую маску исключить из IoU
- Маршрут «чертежи» · Заранее выделить границы стены, крыла и дома с гаражом.
- Основание вопроса · [README.md](../ijs/README.md#L84)
- Дополнительный контекст · [Источник S1](<https://stockholmslansmuseum.se/byggnadswebben/arkitekturstilar/byggnadsguide/egnahem-smahus-och-villor/1920-1950-tal/>) · Stockholms läns museum, Swedish Grace · Местное описание связывает симметрию с конкретным периодом.
- Решение для опыта · Зеркальность считать признаком, без обязательной симметрии.
- Карточки · [RY14](<https://www.emerald.com/arch/article/doi/10.1108/ARCH-04-2026-0295/1403817/Assessing-architectural-facade-character-from-line>) (Разделы текста), [S2](<https://byggogbevar.no/media/1120/veileder_nettfil.pdf#page=9>) (Руководство), [X1](<https://www.mdpi.com/2073-8994/12/9/1438>) (Работа или статистика)
- Связанные работы · [S1](<https://stockholmslansmuseum.se/byggnadswebben/arkitekturstilar/byggnadsguide/egnahem-smahus-och-villor/1920-1950-tal/>) (Описание или архив) · Методы · —
- Повторно использовать · — · Сравнить · 34 35 38

### 05 · Пропорции по этажам и комнатам

- **частично** · [rooms](../../tools/hybrid/fresh/synth/rooms.mjs) · [zones.formats](../../tests/synthetic-rooms.test.mjs) · [Опыт D68](d68.md) · Явные зоны по этажам, без восстановления назначения.
- Условие · Хранить ширину и высоту отдельно. Для сравнения на оси нужна пара этажей
- Маршрут «чертежи» · Разнести пропорции по комнате и этажу, отдельно мансарда.
- Основание вопроса · [README.md](../ijs/README.md#L85)
- Дополнительный контекст · [Источник E2](<https://her.derbyshire.gov.uk/Monument/MDR12323>) · Brook House Farmhouse, запись National Heritage List · Над тремя окнами расположены три сходных меньшего размера.
- Решение для опыта · Не копировать размеры автоматически на весь дом.
- Карточки · —
- Связанные работы · [E2](<https://her.derbyshire.gov.uk/Monument/MDR12323>) (Описание или архив), [L1](<https://www.scielo.cl/scielo.php?lng=es&nrm=iso&pid=S0717-69962012000300010&script=sci_arttext>) (Описание или архив) · Методы · —
- Повторно использовать · 01 · Сравнить · 30 53 78

### 06 · Площадь окон относительно стены

- **измерение** · [openings](../../tools/hybrid/fresh/synth/openings.mjs) · [windowRatio, envelopeArea](../../tests/synthetic-openings.test.mjs) · [Опыт D66](d66.md) · До карниза, площадь с фронтоном отдельно.
- Условие · Единый контур до карниза. Стены без окон сохранять с нулём
- Маршрут «чертежи» · Сохранить знаменатели с фронтоном и без него, измерять внешнюю рамку.
- Основание вопроса · [README.md](../ijs/README.md#L86)
- Карточка вопроса · [Источник RY08](<https://www.mdpi.com/2075-5309/14/7/1938>) · Статья, абзац о доле проёмов и типах крыльца · В примерах Мазендерана доля всех проёмов варьирует между домами.
- Решение для опыта · Не ставить местное значение целью для чистого стекла.
- Карточки · [RY08](<https://www.mdpi.com/2075-5309/14/7/1938>) (Разделы текста)
- Связанные работы · [S3](<https://backend.orbit.dtu.dk/ws/files/102282052/Lies_Vanhoutteghem_Thesis.pdf#page=62>) (Расчёт), [P1](<https://www.mdpi.com/1996-1073/17/10/2360>) (Расчёт), [F1](<https://www.sciencedirect.com/science/article/pii/S2095263516300012>) (Работа или статистика) · Методы · —
- Повторно использовать · — · Сравнить · 07 29 54

### 07 · Стекло, свет и перегрев

- **частично** · [daylight](../../tools/hybrid/fresh/synth/daylight.mjs) · [daylight.transmission, outdoor, points](../../tests/synthetic-daylight.test.mjs) · [Опыт D86](d86.md) · Вклад неба через стекло, без климата и тепловой модели.
- Условие · Комнаты с глубиной и площадью, состав стекла, климат, север, тени и вентиляция
- Маршрут «среда» · Разметить стекло, ориентацию и соседние препятствия до расчётов среды.
- Основание вопроса · [README.md](../ijs/README.md#L87)
- Карточка вопроса · [Источник S3](<https://backend.orbit.dtu.dk/ws/files/102282052/Lies_Vanhoutteghem_Thesis.pdf#page=10>) · Диссертация, PDF с. 10 и 20 · Площадь остекления к полу обсуждается вместе с дневным светом и перегревом.
- Решение для опыта · Считать по помещениям, тепловой вывод требует отдельной модели.
- Карточки · [RY15](<https://eprints.science-line.com/id/eprint/1046/>) (Аннотация), [RM06](<https://reference-global.com/article/10.5334/bc.120?tab=article>) (Разделы текста), [S3](<https://backend.orbit.dtu.dk/ws/files/102282052/Lies_Vanhoutteghem_Thesis.pdf#page=62>) (Расчёт), [F1](<https://www.sciencedirect.com/science/article/pii/S2095263516300012>) (Работа или статистика), [C2](<https://www.mdpi.com/2075-5309/16/16/3237>) (Расчёт), [S4](<https://ri.diva-portal.org/smash/get/diva2%3A962653/FULLTEXT01.pdf#page=30>) (Руководство)
- Связанные работы · [P1](<https://www.mdpi.com/1996-1073/17/10/2360>) (Расчёт) · Методы · [G036.1](<https://www.sciencedirect.com/science/article/pii/S2096579623000256>) (Аннотация)
- Повторно использовать · 06 · Сравнить · 06 25 82 83 85

### 08 · Улица, двор и приватность

- **частично** · [views](../../tools/hybrid/fresh/synth/views.mjs) · [viewStudy.observers, street](../../tests/synthetic-views.test.mjs) · [Опыт D81](d81.md) · Одна точка комнаты и выбранные наблюдатели, без оценки жителями.
- Условие · Определены двор и улица, положения наблюдателей, ограждения и жилая зона
- Маршрут «люди» · Нужны точки наблюдения с улицы и ответы жителей о приватности.
- Основание вопроса · [README.md](../ijs/README.md#L88)
- Дополнительный контекст · [Источник J1](<https://www.jstage.jst.go.jp/article/aija/77/672/77_672_351/_article/-char/en>) · Abstract, visual continuity · Связь двора и гостиной описана через видимость и расположение.
- Решение для опыта · Геометрическая видимость не определяет приватность.
- Карточки · [A1](<https://www.mdpi.com/2413-8851/2/2/41>) (Работа или статистика), [F2](<https://journals.sagepub.com/doi/10.1177/1206331220961264>) (Работа или статистика)
- Связанные работы · [J1](<https://www.jstage.jst.go.jp/article/aija/77/672/77_672_351/_article/-char/en>) (Работа или статистика), [J2](<https://www.jstage.jst.go.jp/article/aija/77/673/77_535/_article/-char/en>) (Работа или статистика), [RM05](<https://www.jstage.jst.go.jp/article/aije/87/802/87_809/_article/-char/en>) (Аннотация) · Методы · —
- Повторно использовать · 06 · Сравнить · 21 26 64 74 84

### 09 · Положение двери и улица

- **частично** · [approach](../../tools/hybrid/fresh/synth/approach.mjs) · [entry, wallOffset, gateOffset](../../tests/synthetic-approach.test.mjs) · [Опыт D75](d75.md) · Главный вход первой стены, без прогноза по независимой разметке.
- Условие · Роль двери проверена. Смещение можно измерить и без сведений об улице
- Маршрут «участок» · Брать роль двери из отдельного источника, скрывать подсказки при прогнозе.
- Основание вопроса · [README.md](../ijs/README.md#L89)
- Дополнительный контекст · [Источник E3](<https://ideal-homes.gre.ac.uk/case-studies/danson-estate/3.html>) · Danson Estate, описание плана с боковой дверью · Вход бывает сбоку дома.
- Решение для опыта · Не восстанавливать улицу по положению дверей.
- Карточки · [JD06](<https://www.gla.ac.uk/schools/humanities/research/historyresearch/researchprojects/housingandwellbeing/onlineoralhistoryresource/>) (Интервью из архива), [J5](<https://www.jstage.jst.go.jp/article/uhs1993/2004/47/2004_17/_article/-char/en>) (Аннотация)
- Связанные работы · [E2](<https://her.derbyshire.gov.uk/Monument/MDR12323>) (Описание или архив), [K1](<https://www.jstage.jst.go.jp/article/jila1934/55/5/55_5_313/_pdf#page=3>) (Работа или статистика), [E3](<https://ideal-homes.gre.ac.uk/case-studies/danson-estate/3.html>) (Описание или архив) · Методы · —
- Повторно использовать · — · Сравнить · 26 35 64 81

### 10 · Длина и угол подхода

- **измерение** · [approach](../../tools/hybrid/fresh/synth/approach.mjs) · [length, ratio, stairAngle, doorAngle, turns](../../tests/synthetic-approach.test.mjs) · [Опыт D75](d75.md) · Плоская полоса перед первой стеной, квадратный габарит и прямоугольные преграды.
- Условие · Указаны калитка и проходимая траектория до двери
- Маршрут «участок» · Сопоставить прямое расстояние с длиной и поворотами реального пути.
- Основание вопроса · [README.md](../ijs/README.md#L90)
- Карточка вопроса · [Источник K1](<https://www.jstage.jst.go.jp/article/jila1934/55/5/55_5_313/_pdf#page=6>) · PDF с. 6, Summary · Авторы различают формы подхода и описывают смещение ворот относительно входа.
- Решение для опыта · Хранить смещение и маршрут отдельно.
- Карточки · [M12](<https://www.jstage.jst.go.jp/article/aija/64/525/64_KJ00004223496/_article/-char/en>) (Аннотация), [K1](<https://www.jstage.jst.go.jp/article/jila1934/55/5/55_5_313/_pdf#page=3>) (Работа или статистика)
- Связанные работы · — · Методы · —
- Повторно использовать · 09 · Сравнить · 32

### 11 · Видимость и поиск двери

- **частично** · [approach](../../tools/hybrid/fresh/synth/approach.mjs) · [visible, gateVisible](../../tests/synthetic-approach.test.mjs) · [Опыт D75](d75.md) · Доля видимых точек двери, нет времени и ошибок поиска.
- Условие · Вид с точки подхода, разметка входа, навеса и ворот. Записать время и ошибки
- Маршрут «люди» · Считать ошибки поиска входа отдельно от симпатии к дому.
- Основание вопроса · [README.md](../ijs/README.md#L91)
- Карточка вопроса · [Источник E8](<https://www.lichfielddc.gov.uk/downloads/file/2690/lichfield-district-design-code-december-2024#page=95>) · Lichfield, PDF с. 95 · Руководство требует различимости входов в своём контексте.
- Решение для опыта · Доля видимой двери не даёт времени поиска.
- Карточки · [E8](<https://www.lichfielddc.gov.uk/downloads/file/2690/lichfield-district-design-code-december-2024#page=95>) (Руководство), [E9](<https://reat.cardiff.ac.uk/downloads/REAT-2.0-User-Manual.pdf#page=22>) (Руководство)
- Связанные работы · [M12](<https://www.jstage.jst.go.jp/article/aija/64/525/64_KJ00004223496/_article/-char/en>) (Аннотация), [E3](<https://ideal-homes.gre.ac.uk/case-studies/danson-estate/3.html>) (Описание или архив), [X3](<https://www.sciencedirect.com/science/article/pii/S0001691825014404>) (Работа или статистика) · Методы · —
- Повторно использовать · 09 10 · Сравнить · 32 39 41

### 12 · Порог и перепады пути

- **частично** · [approach](../../tools/hybrid/fresh/synth/approach.mjs) · [levels, stairs, threshold, doorWidth](../../tests/synthetic-approach.test.mjs) · [Опыт D75](d75.md) · Известны отметки до входа, нет узла порога и данных об удобстве.
- Условие · Нужны отметки пути, ширины, узел порога и ступени
- Маршрут «участок» · Нужны высоты пути, площадки и порога, показывать пропуски.
- Основание вопроса · [README.md](../ijs/README.md#L92)
- Карточка вопроса · [Источник U1](<https://pubmed.ncbi.nlm.nih.gov/26477863/>) · PubMed 26477863, Abstract, Objective · Сравниваются предпочтения по домам с комплексом признаков доступности.
- Решение для опыта · Не приписывать предпочтение отдельной ступени.
- Карточки · [U1](<https://pubmed.ncbi.nlm.nih.gov/26477863/>) (Аннотация)
- Связанные работы · — · Методы · —
- Повторно использовать · 09 10 · Сравнить · 49

### 13 · Тип, сторона и глубина

- **частично** · [decks](../../tools/hybrid/fresh/synth/decks.mjs) · [type, wall, projection, cover](../../tests/synthetic-decks.test.mjs) · [Опыт D70](d70.md) · Пристенные настилы без отдельного портика.
- Условие · Разрез и план позволяют отличить настил, веранду, крыльцо и балкон
- Маршрут «участок» · Разнести крыльцо, портик, террасу, площадку и тип покрытия.
- Основание вопроса · [README.md](../ijs/README.md#L93)
- Дополнительный контекст · [Источник I1](<https://www.jstage.jst.go.jp/article/aija/86/785/86_2021/_article/-char/en>) · Abstract, проекты Silaban 1970-х · У дома различаются передняя и задняя веранды и их связи с комнатами.
- Решение для опыта · Положение и доступ кодировать независимо.
- Карточки · —
- Связанные работы · [I1](<https://www.jstage.jst.go.jp/article/aija/86/785/86_2021/_article/-char/en>) (Аннотация), [B1](<https://anais-siiepe.ufpel.edu.br/2016/SA_01707.pdf#page=1>) (Работа или статистика), [U2](<https://journals.sagepub.com/doi/10.1177/001391659803000501>) (Аннотация) · Методы · —
- Повторно использовать · — · Сравнить · 45 46 64

### 14 · Площадка как связь крыльев

- **измерение** · [veranda](../../tools/hybrid/fresh/synth/veranda.mjs) · [decks.across, passages, links](../../tests/synthetic-veranda.test.mjs) · [Опыт D77](d77.md) · Число переходов по заданной смежности одного этажа, без проверки пути внутри комнат.
- Условие · Проверить все проходы и внутренний обход при удалении веранды
- Маршрут «чертежи» · Сравнить смежность крыльев до и после добавления веранды.
- Основание вопроса · [README.md](../ijs/README.md#L94)
- Карточка вопроса · [Источник B1](<https://anais-siiepe.ufpel.edu.br/2016/SA_01707.pdf#page=1>) · PDF с. 1, varanda · Веранда рассматривается как соединяющий элемент частей композиции.
- Решение для опыта · Проверять разрыв и возможность обхода по заданному плану.
- Карточки · [M08](<https://www.jstage.jst.go.jp/article/aija/62/497/62_KJ00004222154/_article/-char/ja>) (Аннотация), [B1](<https://anais-siiepe.ufpel.edu.br/2016/SA_01707.pdf#page=1>) (Работа или статистика)
- Связанные работы · [I1](<https://www.jstage.jst.go.jp/article/aija/86/785/86_2021/_article/-char/en>) (Аннотация) · Методы · —
- Повторно использовать · 13 · Сравнить · 47 66

### 15 · Покрытие и затенение места отдыха

- **измерение** · [shade](../../tools/hybrid/fresh/synth/shade.mjs) · [coverRatio, shade.hours.decks, seat](../../tests/synthetic-shade.test.mjs) · [Опыт D76](d76.md) · Выбранная зона и часы прямого солнца, нет наблюдений за людьми.
- Условие · Нужны размеры покрытия, разрез, координаты и часы расчёта
- Маршрут «среда» · Разметить место и время пребывания, затем считать затенение.
- Основание вопроса · [README.md](../ijs/README.md#L95)
- Карточка вопроса · [Источник JD05](<https://www.jstage.jst.go.jp/article/aija/77/676/77_1365/_article/-char/ja/>) · Abstract, furnishings of courtyards · В анализе двора выделены верхние покрытия и оборудование.
- Решение для опыта · Покрытие в плане не равно тени в данный час.
- Карточки · [JD05](<https://www.jstage.jst.go.jp/article/aija/77/676/77_1365/_article/-char/ja/>) (Аннотация)
- Связанные работы · [I1](<https://www.jstage.jst.go.jp/article/aija/86/785/86_2021/_article/-char/en>) (Аннотация), [S2](<https://byggogbevar.no/media/1120/veileder_nettfil.pdf#page=9>) (Руководство) · Методы · —
- Повторно использовать · 13 · Сравнить · 25 49

### 16 · Доступ и фактическое использование

- **нужны данные** · — · Нет журнала пользования настилом.
- Условие · Построенный дом, видимость и наблюдения или опрос по видам занятий
- Маршрут «люди» · Проверить рассказами жителей, какой выход используется ежедневно.
- Основание вопроса · [README.md](../ijs/README.md#L96)
- Карточка вопроса · [Источник W02](<https://hta.org.uk/media/sepo0h2t/hta-19769-value-of-gardens-report-3.pdf#page=5>) · Value of Gardens, PDF с. 5, рис. 3 · Отдых в саду устанавливается по ответам людей.
- Решение для опыта · Оставить использование неизвестным без наблюдений.
- Карточки · [JD04](<https://www.mdpi.com/2075-5309/11/6/262>) (Аннотация и рисунок), [W02](<https://hta.org.uk/media/sepo0h2t/hta-19769-value-of-gardens-report-3.pdf>) (Опрос), [W03](<https://ucrisportal.univie.ac.at/en/publications/spending-time-in-the-garden-is-positively-associated-with-health-/>) (Аннотация), [U2](<https://journals.sagepub.com/doi/10.1177/001391659803000501>) (Аннотация)
- Связанные работы · [A1](<https://www.mdpi.com/2413-8851/2/2/41>) (Работа или статистика), [F2](<https://journals.sagepub.com/doi/10.1177/1206331220961264>) (Работа или статистика) · Методы · —
- Повторно использовать · 10 13 · Сравнить · 49 50 65

### 17 · Крыша, свесы и примыкания

- **частично** · [wings](../../tools/hybrid/fresh/synth/wings.mjs) · [blocks.planes, join.top](../../tests/synthetic-wings.test.mjs) · [Опыт D69](d69.md) · Стыки низких крыльев без свесов и ендов.
- Условие · Есть проекции, уклоны и границы основной части и дополнений
- Маршрут «чертежи» · Проверить соответствие свесов и стыков выбранной модели объёма.
- Основание вопроса · [README.md](../ijs/README.md#L97)
- Дополнительный контекст · [Источник S2](<https://byggogbevar.no/media/1120/veileder_nettfil.pdf#page=10>) · PDF с. 10, Saltak · Вылет двускатной крыши отмечен как отдельный признак.
- Решение для опыта · Стык геометрии крыла не определяет свес.
- Карточки · [RY10](<https://www.jstage.jst.go.jp/article/jssdj/50/2/50_KJ00000848360/_article/-char/en>) (Аннотация)
- Связанные работы · [S1](<https://stockholmslansmuseum.se/byggnadswebben/arkitekturstilar/byggnadsguide/egnahem-smahus-och-villor/1920-1950-tal/>) (Описание или архив), [S2](<https://byggogbevar.no/media/1120/veileder_nettfil.pdf#page=9>) (Руководство), [E5](<https://www.dorsetcouncil.gov.uk/documents/35024/292855/07%2B180427%2BMotcombe%2BDesign%2BGuidelines%2BV.2%2Blowres.pdf/02974174-1688-5fa3-8b48-717dbb8b2715#page=23>) (Руководство) · Методы · [G016.1](<https://course.khoury.northeastern.edu/cs5150f13/readings/muller_buildings.pdf#page=1>) (Разделы)
- Повторно использовать · — · Сравнить · 36 57

### 18 · Обрамление, створки и декор

- **измерение** · [details](../../tools/hybrid/fresh/synth/details.mjs) · [grid, casing, parts](../../tests/synthetic-details.test.mjs) · [Опыт D72](d72.md) · Прямоугольные профили, отдельные слои рам, делений и накладок, без резьбы.
- Условие · Реальный слой деталей. Отличать отсутствие детали от отсутствия слоя
- Маршрут «чертежи» · Отделить рисунок рамы от границ проёма и наличника по деталям.
- Основание вопроса · [README.md](../ijs/README.md#L98)
- Дополнительный контекст · [Источник R1](<https://odnt-tver.ru/%D0%BD%D0%B5%D0%BC%D0%B0%D1%82%D0%B5%D1%80%D0%B8%D0%B0%D0%BB%D1%8C%D0%BD%D0%BE%D0%B5-%D0%BD%D0%B0%D1%81%D0%BB%D0%B5%D0%B4%D0%B8%D0%B5/%D0%BE%D0%B1%D1%8A%D0%B5%D0%BA%D1%82-%D0%BE%D1%81%D0%BE%D0%B1%D0%B5%D0%BD%D0%BD%D0%BE%D1%81%D1%82%D0%B8-%D0%B0%D1%80%D1%85%D0%B8%D1%82%D0%B5%D0%BA%D1%82%D1%83%D1%80%D0%BD%D0%BE%D0%B9-%D0%B4%D0%BE/>) · ОДНТ Тверь, описание коллекции наличников · Деревянное резное обрамление документируется как самостоятельная деталь.
- Решение для опыта · Варьировать наружную обкладку отдельно от переплёта.
- Карточки · [S1](<https://stockholmslansmuseum.se/byggnadswebben/arkitekturstilar/byggnadsguide/egnahem-smahus-och-villor/1920-1950-tal/>) (Описание или архив), [C1](<https://www.mdpi.com/2075-5309/16/2/380>) (Работа или статистика)
- Связанные работы · [R1](<https://odnt-tver.ru/%D0%BD%D0%B5%D0%BC%D0%B0%D1%82%D0%B5%D1%80%D0%B8%D0%B0%D0%BB%D1%8C%D0%BD%D0%BE%D0%B5-%D0%BD%D0%B0%D1%81%D0%BB%D0%B5%D0%B4%D0%B8%D0%B5/%D0%BE%D0%B1%D1%8A%D0%B5%D0%BA%D1%82-%D0%BE%D1%81%D0%BE%D0%B1%D0%B5%D0%BD%D0%BD%D0%BE%D1%81%D1%82%D0%B8-%D0%B0%D1%80%D1%85%D0%B8%D1%82%D0%B5%D0%BA%D1%82%D1%83%D1%80%D0%BD%D0%BE%D0%B9-%D0%B4%D0%BE/>) (Описание или архив), [S2](<https://byggogbevar.no/media/1120/veileder_nettfil.pdf#page=9>) (Руководство) · Методы · —
- Повторно использовать · — · Сравнить · 53 70 85

### 19 · Материалы и смена отделки

- **измерение** · [finishes](../../tools/hybrid/fresh/synth/finishes.mjs) · [finish, bands, area](../../tests/synthetic-finishes.test.mjs) · [Опыт D71](d71.md) · Зоны в координатах стен, без толщины слоёв и подрезки плит.
- Условие · Зоны отделки и сопоставимые цвета по частям дома. Не смешивать разные условия съёмки
- Маршрут «чертежи» · Размечать смену плоскости и материала раздельно.
- Основание вопроса · [README.md](../ijs/README.md#L99)
- Карточка вопроса · [Источник S8](<https://www.diva-portal.org/smash/get/diva2%3A8790/FULLTEXT01.pdf#page=1>) · PDF с. 1, Fridell Anter, Perceived colour of painted facades · Предмет исследования — воспринимаемый цвет окрашенных поверхностей.
- Решение для опыта · Номинальные цвета и площади не заменяют восприятие.
- Карточки · [EV06](<https://www.jstage.jst.go.jp/article/jjske/16/3/16_TJSKE-D-17-00001/_article>) (Аннотация), [X3](<https://www.sciencedirect.com/science/article/pii/S0001691825014404>) (Работа или статистика), [X4](<https://github.com/k-pohlmann/artificial-house-facades>) (Описание или архив), [S8](<https://www.diva-portal.org/smash/get/diva2%3A8790/FULLTEXT01.pdf#page=14>) (Работа или статистика), [P2](<https://www.researchgate.net/publication/379054884_Would_you_rather_live_in_the_gray_or_pink_building_Acceptance_of_colored_facades_of_apartment_blocks_among_architects_and_laypersons_and_their_relationship_to_cultural_capital>) (Аннотация), [C3](<https://www.mdpi.com/2075-5309/14/6/1758>) (Аннотация)
- Связанные работы · [RY03](<https://www.jstage.jst.go.jp/article/aija/91/845/91_1788/_article/-char/en>) (Аннотация), [S1](<https://stockholmslansmuseum.se/byggnadswebben/arkitekturstilar/byggnadsguide/egnahem-smahus-och-villor/1920-1950-tal/>) (Описание или архив), [E5](<https://www.dorsetcouncil.gov.uk/documents/35024/292855/07%2B180427%2BMotcombe%2BDesign%2BGuidelines%2BV.2%2Blowres.pdf/02974174-1688-5fa3-8b48-717dbb8b2715#page=23>) (Руководство) · Методы · —
- Повторно использовать · — · Сравнить · 33 59 72

### 20 · Сложность, выразительность и выбор

- **нужны данные** · — · Нет оценок сложности людьми.
- Условие · Контролируемые варианты с одним изменением, отдельный вопрос на каждый исход
- Маршрут «люди» · Оценивать сложность и привлекательность разными вопросами на тех же парах.
- Основание вопроса · [README.md](../ijs/README.md#L100)
- Дополнительный контекст · [Источник T1](<https://avesis.gazi.edu.tr/yayin/c764d73a-2302-47ff-9bcd-662aefed6409/architecture-and-engineering-students-evaluations-of-house-facades-preference-complexity-and-impressiveness>) · Аннотация AVESİS, Анкара · Сравнивались группы домов с разной степенью изменения фасадов владельцами.
- Решение для опыта · Сложность, выразительность и предпочтение требуют отдельных оценок.
- Карточки · [EV03](<https://journals.sagepub.com/doi/10.1177/001391659803000305>) (Аннотация), [V07](<https://etd.repository.ugm.ac.id/penelitian/detail/277172>) (Аннотация), [V10](<https://www.scielo.br/scielo.php?pid=S1678-86212021000400291&script=sci_arttext>) (Аннотация), [RY03](<https://www.jstage.jst.go.jp/article/aija/91/845/91_1788/_article/-char/en>) (Аннотация), [RY16](<https://www.mae.co.uk/assets/pdfs/151123_Mae_Architects_What_Home_Buyers_Want_Housing_Architecture.pdf>) (Разделы текста)
- Связанные работы · [T1](<https://avesis.gazi.edu.tr/yayin/c764d73a-2302-47ff-9bcd-662aefed6409/architecture-and-engineering-students-evaluations-of-house-facades-preference-complexity-and-impressiveness>) (Аннотация), [X2](<https://www.mdpi.com/2504-3110/7/2/139>) (Работа или статистика), [X3](<https://www.sciencedirect.com/science/article/pii/S0001691825014404>) (Работа или статистика), [E4](<https://etheses.whiterose.ac.uk/id/eprint/25483/>) (Аннотация) · Методы · —
- Повторно использовать · — · Сравнить · 31 42 43 59

### 21 · Две уличные стороны

- **измерение** · [orientation](../../tools/hybrid/fresh/synth/orientation.mjs) · [plot.bounds, streets, public](../../tests/synthetic-orientation.test.mjs) · [Опыт D79](d79.md) · Улицы заданы для прямоугольного участка, частичное обращение засчитывает всю стену.
- Условие · Угловой участок, размечены обе улицы и остальные стороны
- Маршрут «участок» · Нужны угловые участки с двумя подтверждёнными уличными сторонами.
- Основание вопроса · [README.md](../ijs/README.md#L101)
- Карточка вопроса · [Источник E5](<https://www.dorsetcouncil.gov.uk/documents/35024/292855/07%2B180427%2BMotcombe%2BDesign%2BGuidelines%2BV.2%2Blowres.pdf/02974174-1688-5fa3-8b48-717dbb8b2715#page=23>) · Motcombe, раздел F, Corner buildings · Угловая застройка выделена в самостоятельную категорию.
- Решение для опыта · Вторую улицу задавать явно.
- Карточки · [G12](<https://journals.sagepub.com/doi/abs/10.1177/2399808317734207>) (Аннотация), [E5](<https://www.dorsetcouncil.gov.uk/documents/35024/292855/07%2B180427%2BMotcombe%2BDesign%2BGuidelines%2BV.2%2Blowres.pdf/02974174-1688-5fa3-8b48-717dbb8b2715#page=23>) (Руководство)
- Связанные работы · [J1](<https://www.jstage.jst.go.jp/article/aija/77/672/77_672_351/_article/-char/en>) (Работа или статистика) · Методы · —
- Повторно использовать · 06 09 · Сравнить · 08 26 81

### 22 · Ближайший формат на другой стороне

- **измерение** · [composition](../../tools/hybrid/fresh/synth/composition.mjs) · [levels.nearest](../../tests/synthetic-composition.test.mjs) · [Опыт D67](d67.md) · Расстояние размеров и перестановки внутри этажа.
- Условие · Минимум две стороны с окнами, исходные размеры до округления
- Маршрут «чертежи» · Сравнивать совпадения размеров с перестановками внутри дома.
- Основание вопроса · [README.md](../ijs/README.md#L102)
- Дополнительный контекст · [Источник J3](<https://www.jstage.jst.go.jp/article/aija/73/629/73_629_1643/_article/-char/en>) · Abstract, sorts and position · Сопоставляются форма, размер, глубина и положение окон.
- Решение для опыта · Ближайшее по размеру окно — наш способ сравнения.
- Карточки · —
- Связанные работы · [J3](<https://www.jstage.jst.go.jp/article/aija/73/629/73_629_1643/_article/-char/en>) (Работа или статистика) · Методы · —
- Повторно использовать · — · Сравнить · 28 71

### 23 · Формат у края стены

- **измерение** · [boundaries](../../tools/hybrid/fresh/synth/boundaries.mjs) · [windows.edge, nearest, angle](../../tests/synthetic-boundaries.test.mjs) · [Опыт D83](d83.md) · До двух концов открытого участка этажа, формат и ширина отдельно.
- Условие · Известны края стены, углы и торцы крыла
- Маршрут «чертежи» · Контролировать расстояние до угла и размер самого окна.
- Основание вопроса · [README.md](../ijs/README.md#L103)
- Дополнительный контекст · [Источник J3](<https://www.jstage.jst.go.jp/article/aija/73/629/73_629_1643/_article/-char/en>) · Abstract, center / corner · Положение в центре и у угла различается.
- Решение для опыта · Отступ от края считать в координатах стены.
- Карточки · —
- Связанные работы · [E2](<https://her.derbyshire.gov.uk/Monument/MDR12323>) (Описание или архив), [J3](<https://www.jstage.jst.go.jp/article/aija/73/629/73_629_1643/_article/-char/en>) (Работа или статистика) · Методы · —
- Повторно использовать · 05 · Сравнить · 24 55

### 24 · Крупнейшее окно и его положение

- **измерение** · [composition](../../tools/hybrid/fresh/synth/composition.mjs) · [largest](../../tests/synthetic-composition.test.mjs) · [Опыт D67](d67.md) · Все максимумы одной стены по площади.
- Условие · Есть остальные окна для сравнения, все максимумы и привязка к комнате
- Маршрут «чертежи» · Сопоставить положение максимального окна с комнатой и участком стены.
- Основание вопроса · [README.md](../ijs/README.md#L104)
- Дополнительный контекст · [Источник J3](<https://www.jstage.jst.go.jp/article/aija/73/629/73_629_1643/_article/-char/en>) · Abstract, shape / size / depth · Размер и положение — разные признаки.
- Решение для опыта · Максимум площади не устанавливает назначение.
- Карточки · [L1](<https://www.scielo.cl/scielo.php?lng=es&nrm=iso&pid=S0717-69962012000300010&script=sci_arttext>) (Описание или архив)
- Связанные работы · [J3](<https://www.jstage.jst.go.jp/article/aija/73/629/73_629_1643/_article/-char/en>) (Работа или статистика) · Методы · —
- Повторно использовать · 05 · Сравнить · 23 79

### 25 · Влияние выноса на тень окна

- **измерение** · [shade](../../tools/hybrid/fresh/synth/shade.mjs) · [sunStudy, glass.without, delta](../../tests/synthetic-shade.test.mjs) · [Опыт D76](d76.md) · Сохраняются прямые лучи ясного неба, без расчёта освещённости комнат.
- Условие · Две геометрии одного дома с элементом и без него, одинаковые часы и климат
- Маршрут «среда» · Изолировать эффект глубины выноса при известной ориентации.
- Основание вопроса · [README.md](../ijs/README.md#L105)
- Карточка вопроса · [Источник S5](<https://odr.chalmers.se/server/api/core/bitstreams/ded80afd-eea5-47c5-a354-8fff59f5c1e7/content#page=16>) · Vallda Heberg, PDF с. 16 и 30 · Балкон и навес используются для затенения части окон.
- Решение для опыта · Проверять изменение тени с теми же окнами.
- Карточки · [S5](<https://odr.chalmers.se/server/api/core/bitstreams/ded80afd-eea5-47c5-a354-8fff59f5c1e7/content#page=25>) (Описание или архив), [I2](<https://open.metu.edu.tr/handle/11511/68191>) (Аннотация)
- Связанные работы · [S4](<https://ri.diva-portal.org/smash/get/diva2%3A962653/FULLTEXT01.pdf#page=30>) (Руководство), [S6](<https://venticool.eu/files/venticool_AIVC_v03_TOC.pdf#page=42>) (Работа или статистика) · Методы · [G036.1](<https://www.sciencedirect.com/science/article/pii/S2096579623000256>) (Аннотация)
- Повторно использовать · 17 · Сравнить · 07 15

### 26 · Вход и жилые окна у улицы

- **частично** · [streetRooms](../../tools/hybrid/fresh/synth/streetRooms.mjs) · [entryGap, proximity, streetWindows](../../tests/synthetic-streetRooms.test.mjs) · [Опыт D92](d92.md) · Первый этаж у двери, явные зоны и улицы, без оград вдоль границы.
- Условие · Известны уличные границы, длина фасада, ограждения и назначение комнат
- Маршрут «участок» · Проверить улицу и назначение комнаты отдельно от близости окна к двери.
- Основание вопроса · [README.md](../ijs/README.md#L106)
- Карточка вопроса · [Источник E6](<https://discovery.ucl.ac.uk/id/eprint/10106239/1/Place%20Alliance%20-%20A%20Housing%20Design%20Audit%20for%20England_2020_Final%20small.pdf#page=55>) · Housing Design Audit, PDF с. 55 · Активный фронт описан через двери и окна на улицу.
- Решение для опыта · Различать выход комнаты на улицу и наличие там окна.
- Карточки · [JD03](<https://www.mdpi.com/2413-8851/2/3/87>) (Разделы текста), [E6](<https://discovery.ucl.ac.uk/id/eprint/10106239/1/Place%20Alliance%20-%20A%20Housing%20Design%20Audit%20for%20England_2020_Final%20small.pdf#page=40>) (Работа или статистика), [J7](<https://www.jstage.jst.go.jp/article/aija/82/733/82_625/_pdf/-char/ja#page=4>) (Работа или статистика)
- Связанные работы · [E3](<https://ideal-homes.gre.ac.uk/case-studies/danson-estate/3.html>) (Описание или архив), [K1](<https://www.jstage.jst.go.jp/article/jila1934/55/5/55_5_313/_pdf#page=3>) (Работа или статистика) · Методы · [A002.1](<https://pure.kaist.ac.kr/en/publications/form-style-and-function-a-constraint-based-generative-system-for-/>) (Аннотация)
- Повторно использовать · 09 · Сравнить · 08 09 21 81

### 27 · Наличие площадки и выход из общей зоны

- **частично** · [decks](../../tools/hybrid/fresh/synth/decks.mjs) · [room, use, door](../../tests/synthetic-decks.test.mjs) · [Опыт D70](d70.md) · Установлен выход по заданной зоне без проверки проходов внутри.
- Условие · Для частоты нужны дома с площадкой и подтверждённо без неё. Для выхода нужна дверь
- Маршрут «участок» · Установить площадку независимо от наличия прямого выхода из общей зоны.
- Основание вопроса · [README.md](../ijs/README.md#L107)
- Карточка вопроса · [Источник R3](<https://marhi.ru/AMIT/2025/1kvart25/PDF/05_zhuravlev.pdf#page=4>) · Журавлёв, PDF с. 4–5, рис. 4а · Описаны связи общей зоны и открытой террасы.
- Решение для опыта · Не считать окно доказательством прохода.
- Карточки · [R3](<https://marhi.ru/AMIT/2025/1kvart25/PDF/05_zhuravlev.pdf#page=1>) (Работа или статистика)
- Связанные работы · [U3](<https://www2.census.gov/programs-surveys/soc/tables/time-series/chars/outdoorfeatures.pdf#page=3>) (Работа или статистика), [U4](<https://www.census.gov/construction/chars/interactive/index.html>) (Работа или статистика), [F3](<https://www.jstage.jst.go.jp/article/irspsd/12/1/12_6/_html/-char/en>) (Работа или статистика) · Методы · —
- Повторно использовать · 13 · Сравнить · 45 47 50

### 28 · Сходство размеров внутри стороны

- **измерение** · [composition](../../tools/hybrid/fresh/synth/composition.mjs) · [inside, outside, controlMean](../../tests/synthetic-composition.test.mjs) · [Опыт D67](d67.md) · Перестановки внутри этажа, вырожденный случай constant.
- Условие · На одном этаже нужны и пары одной стороны, и пары разных сторон
- Маршрут «чертежи» · Учитывать варианты одной марки и раздельно ширину, высоту и размер блока.
- Основание вопроса · [README.md](../ijs/README.md#L108)
- Дополнительный контекст · [Источник J3](<https://www.jstage.jst.go.jp/article/aija/73/629/73_629_1643/_article/-char/en>) · Abstract, 12 types · Типы отношений зависят от сочетания свойств окон.
- Решение для опыта · Сходство размеров не требует повторения всех проёмов.
- Карточки · —
- Связанные работы · [J3](<https://www.jstage.jst.go.jp/article/aija/73/629/73_629_1643/_article/-char/en>) (Работа или статистика), [J4](<https://www.jstage.jst.go.jp/article/aija/75/651/75_651_1293/_article/-char/en>) (Аннотация) · Методы · —
- Повторно использовать · — · Сравнить · 22 71 79

### 29 · Все проёмы относительно глухой части

- **измерение** · [openings](../../tools/hybrid/fresh/synth/openings.mjs) · [openToSolid](../../tests/synthetic-openings.test.mjs) · [Опыт D66](d66.md) · С дверями, без арок и цоколя.
- Условие · Вычесть объединение проёмов в том же контуре. Нулевую глухую площадь выделить
- Маршрут «чертежи» · Включить двери и ворота по отдельности, фиксировать контур стены.
- Основание вопроса · [README.md](../ijs/README.md#L109)
- Карточка вопроса · [Источник D1](<https://www.sciencedirect.com/science/article/pii/S0272494412000126>) · Статья, определение void-to-solid ratio · В числителе также двери и арки, в знаменателе глухая часть.
- Решение для опыта · В поддержанном наборе учитывать двери, отдельно считать оконную долю.
- Карточки · [D1](<https://www.sciencedirect.com/science/article/pii/S0272494412000126>) (Работа или статистика)
- Связанные работы · — · Методы · —
- Повторно использовать · 06 · Сравнить · 06

### 30 · Пропорции окна, делений и стены

- **измерение** · [details](../../tools/hybrid/fresh/synth/details.mjs) · [cells, ratio, inner](../../tests/synthetic-details.test.mjs) · [Опыт D72](d72.md) · Световые размеры и пропорции прямоугольных ячеек, режим открывания не задан.
- Условие · Сохранить границы стены, оконной рамки и реальных делений
- Маршрут «чертежи» · Измерять внутренние деления только при видимых переплётах.
- Основание вопроса · [README.md](../ijs/README.md#L110)
- Карточка вопроса · [Источник RY05](<https://dergipark.org.tr/tr/download/article-file/28468#page=11>) · PDF с. 11, выводы о пропорциях · Авторы сопоставляют отношения сторон фасадов и окон.
- Решение для опыта · Считать отношения проёмов и ячеек отдельно, без переноса местных размеров.
- Карточки · [RY05](<https://dergipark.org.tr/tr/download/article-file/28468>) (Разделы текста), [Z1](<https://resource.capetown.gov.za/documentcentre/Documents/Graphics%20and%20educational%20material/Heritage_Advice_Guidelines_Booklet_02.pdf#page=7>) (Руководство), [J4](<https://www.jstage.jst.go.jp/article/aija/75/651/75_651_1293/_article/-char/en>) (Аннотация)
- Связанные работы · — · Методы · —
- Повторно использовать · 05 18 · Сравнить · 05 53

### 31 · Группировка по форме и расстоянию

- **частично** · [openings](../../tools/hybrid/fresh/synth/openings.mjs) · [rhythm, group](../../tests/synthetic-openings.test.mjs) · [Опыт D66](d66.md) · Контраст зазоров, без воспринимаемой группировки.
- Условие · Равная площадь и детализация, независимые оценки порядка и предпочтения
- Маршрут «люди» · Сверить геометрическую группировку с разметкой нескольких людей.
- Основание вопроса · [README.md](../ijs/README.md#L111)
- Карточка вопроса · [Источник X5](<https://www.mdpi.com/1995-8692/17/2/10>) · Abstract, исследование 24 рисунков · Сходство и близость меняли в чёрно-белых стимулах.
- Решение для опыта · Разность зазоров не подтверждает воспринимаемую группу.
- Карточки · [X5](<https://www.mdpi.com/1995-8692/17/2/10>) (Работа или статистика)
- Связанные работы · [T1](<https://avesis.gazi.edu.tr/yayin/c764d73a-2302-47ff-9bcd-662aefed6409/architecture-and-engineering-students-evaluations-of-house-facades-preference-complexity-and-impressiveness>) (Аннотация) · Методы · [F041.1](<https://www.sciencedirect.com/science/article/pii/S2352710226012489>) (Фрагмент)
- Повторно использовать · 03 05 · Сравнить · 20 43 51

### 32 · Подход, дверь и гараж

- **нужны данные** · — · Нет гаража и наблюдателей.
- Условие · Нужны глубина участка, вид с подхода, ширина ворот и ответы о распознавании
- Маршрут «люди» · Проверить путаницу двери с воротами на подходе к дому.
- Основание вопроса · [README.md](../ijs/README.md#L112)
- Карточка вопроса · [Источник RY04](<https://www.jstage.jst.go.jp/article/aija/77/672/77_672_257/_article/-char/en>) · Abstract, типы внешнего пространства · Стоянка выделена наряду с садом и зданием.
- Решение для опыта · Не приравнивать парковку к гаражу или входу.
- Карточки · [RY04](<https://www.jstage.jst.go.jp/article/aija/77/672/77_672_257/_article/-char/en>) (Аннотация), [JD02](<https://journals.sagepub.com/doi/10.1177/0739456X08321799>) (Аннотация), [K2](<https://www.collingwood.ca/sites/default/files/devcomattachments/2021-01-27_50_saunders_street_community_adg.pdf#page=34>) (Руководство)
- Связанные работы · [J5](<https://www.jstage.jst.go.jp/article/uhs1993/2004/47/2004_17/_article/-char/en>) (Аннотация), [E8](<https://www.lichfielddc.gov.uk/downloads/file/2690/lichfield-district-design-code-december-2024#page=95>) (Руководство), [E9](<https://reat.cardiff.ac.uk/downloads/REAT-2.0-User-Manual.pdf#page=22>) (Руководство) · Методы · —
- Повторно использовать · 09 10 · Сравнить · 10 11

### 33 · Цвет стены в сочетании с крышей

- **частично** · [finishes](../../tools/hybrid/fresh/synth/finishes.mjs) · [paletteTarget, roof, trim](../../tests/synthetic-finishes.test.mjs) · [Опыт D71](d71.md) · Расстояния между номинальными цветами с весами площади и длины, без оценки предпочтений.
- Условие · Пары и отдельные цвета на общей геометрии при одинаковом свете
- Маршрут «люди» · Сравнить при фиксированной геометрии и одинаковой передаче цвета.
- Основание вопроса · [README.md](../ijs/README.md#L113)
- Карточка вопроса · [Источник J6](<https://www.jstage.jst.go.jp/article/jila1934/53/5/53_5_239/_article/-char/en>) · Abstract, результат 1 · Оценку сочетаний связывают с типом стены и цветом крыши.
- Решение для опыта · Варьировать роли красок, не ранжировать вкус по контрасту.
- Карточки · [J6](<https://www.jstage.jst.go.jp/article/jila1934/53/5/53_5_239/_article/-char/en>) (Аннотация)
- Связанные работы · [C3](<https://www.mdpi.com/2075-5309/14/6/1758>) (Аннотация), [S8](<https://www.diva-portal.org/smash/get/diva2%3A8790/FULLTEXT01.pdf#page=14>) (Работа или статистика), [P2](<https://www.researchgate.net/publication/379054884_Would_you_rather_live_in_the_gray_or_pink_building_Acceptance_of_colored_facades_of_apartment_blocks_among_architects_and_laypersons_and_their_relationship_to_cultural_capital>) (Аннотация) · Методы · —
- Повторно использовать · 19 · Сравнить · 19 44 59 76

### 34 · Вершина фронтона и окно

- **измерение** · [composition](../../tools/hybrid/fresh/synth/composition.mjs) · [gable.nearest, pairs](../../tests/synthetic-composition.test.mjs) · [Опыт D67](d67.md) · Ось верхнего этажа, без мансарды.
- Условие · Ортогональный торец с фронтоном. Различать глухой, с окном и с парой окон
- Маршрут «чертежи» · Проверить ось фронтона в координатах соответствующего крыла.
- Основание вопроса · [perception.md](../ijs/perception.md#L61)
- Карточка вопроса · [Источник V12](<https://www.essexdesignguide.co.uk/design-details/architectural-details/placing-of-openings/>) · Essex, абзац о front-facing gables · Для традиционного узкого фронтона приводится центральное окно.
- Решение для опыта · Измерять положение относительно вершины только на реальном фронтоне.
- Карточки · [V12](<https://www.essexdesignguide.co.uk/design-details/architectural-details/placing-of-openings/>) (Руководство)
- Связанные работы · [RY01](<https://www.jstage.jst.go.jp/article/aija/75/652/75_652_1615/_pdf>) (Разделы текста) · Методы · —
- Повторно использовать · 17 · Сравнить · 04 56 63

### 35 · Симметрия относительно входа или стены

- **измерение** · [composition](../../tools/hybrid/fresh/synth/composition.mjs) · [entryWindows, windowMirror](../../tests/synthetic-composition.test.mjs) · [Опыт D67](d67.md) · При совпадении осей эффект неразличим.
- Условие · Для различения осей нужна смещённая дверь. Центральную оставить контролем
- Маршрут «чертежи» · Фиксировать ось входа и середину стены до отражения.
- Основание вопроса · [perception.md](../ijs/perception.md#L62)
- Дополнительный контекст · [Источник V12](<https://www.essexdesignguide.co.uk/design-details/architectural-details/placing-of-openings/>) · Essex, абзац о central axis · Для узкого фасада предложена дверь на оси.
- Решение для опыта · Сопоставлять оси двери и стены отдельно.
- Карточки · [V05](<https://journal.uny.ac.id/index.php/inersia/article/view/10355>) (Аннотация), [E2](<https://her.derbyshire.gov.uk/Monument/MDR12323>) (Описание или архив)
- Связанные работы · [V12](<https://www.essexdesignguide.co.uk/design-details/architectural-details/placing-of-openings/>) (Руководство) · Методы · —
- Повторно использовать · 04 09 · Сравнить · 04 09 38

### 36 · Видимая доля крыши

- **измерение** · [roofview](../../tools/hybrid/fresh/synth/roofview.mjs) · [roofView.share, blocks](../../tests/synthetic-roofview.test.mjs) · [Опыт D74](d74.md) · Ортогональная оболочка от пола, без свесов и площадок.
- Условие · Ортогональный вид, границы крыши и корпуса выше цоколя
- Маршрут «чертежи» · Измерить долю проекции крыши при общей точке наблюдения.
- Основание вопроса · [perception.md](../ijs/perception.md#L63)
- Дополнительный контекст · [Источник V05](<https://journal.uny.ac.id/index.php/inersia/article/view/10355>) · Abstract, результат 3 · Сопоставлены видимые пропорции кровли и тела дома.
- Решение для опыта · Указывать ракурс, без универсального отношения площадей.
- Карточки · —
- Связанные работы · [V05](<https://journal.uny.ac.id/index.php/inersia/article/view/10355>) (Аннотация) · Методы · —
- Повторно использовать · 17 · Сравнить · 17 57 67

### 37 · Горизонтали и вертикали по слоям

- **измерение** · [linework](../../tools/hybrid/fresh/synth/linework.mjs) · [lineStudy.hide, horizontalShare](../../tests/synthetic-linework.test.mjs) · [Опыт D73](d73.md) · Отрезки собственной стены без теней, наклон отдельно.
- Условие · Убрать дубли линий. При отсутствии обеих групп долю не определять
- Маршрут «чертежи» · Сопоставить направления линий после разделения контура, отделки и теней.
- Основание вопроса · [perception.md](../ijs/perception.md#L64)
- Дополнительный контекст · [Источник V05](<https://journal.uny.ac.id/index.php/inersia/article/view/10355>) · Abstract, результат 4 · Горизонтали и вертикали относятся к составу элементов фасада.
- Решение для опыта · Длина линий по слоям — отдельный способ измерения.
- Карточки · —
- Связанные работы · [V05](<https://journal.uny.ac.id/index.php/inersia/article/view/10355>) (Аннотация) · Методы · —
- Повторно использовать · 18 · Сравнить · 42 52

### 38 · Центр площади и зрительное равновесие

- **частично** · [balance](../../tools/hybrid/fresh/synth/balance.mjs) · [all, windows, weighted, balanceGoal](../../tests/synthetic-balance.test.mjs) · [Опыт D93](d93.md) · Две маски и номинальный контраст без оценки равновесия людьми.
- Условие · Асимметричные пары, контраст и суждение о балансе. Для простой версии достаточно контура
- Маршрут «люди» · Сопоставить центр маски с оценками равновесия при изменении материала.
- Основание вопроса · [perception.md](../ijs/perception.md#L65)
- Карточка вопроса · [Источник V11](<https://www.mdpi.com/2075-5309/16/2/345>) · Раздел 4.1, mosque facades · Материал исследования — фасады мечетей Эр-Рияда.
- Решение для опыта · Центр проёмов с весом контраста — гипотеза для жилья.
- Карточки · [V11](<https://www.mdpi.com/2075-5309/16/2/345>) (Разделы текста)
- Связанные работы · [V05](<https://journal.uny.ac.id/index.php/inersia/article/view/10355>) (Аннотация) · Методы · —
- Повторно использовать · 06 19 · Сравнить · 04 35

### 39 · Фиксации взгляда с поправкой на площадь

- **нужны данные** · — · Нет траекторий взгляда.
- Условие · Зоны с известной площадью, одинаковая экспозиция и регистрация взгляда
- Маршрут «люди» · Нужны фиксации взгляда и площади областей одного изображения.
- Основание вопроса · [perception.md](../ijs/perception.md#L66)
- Карточка вопроса · [Источник V02](<https://www.auric.or.kr/user/rdoc/DocRdoc.aspx?dn=337090&returnVal=RD_R>) · Abstract, 1 story and 2 stories · Изучалось движение глаз на одноэтажных и двухэтажных домах.
- Решение для опыта · Для частоты фиксаций нужны записи наблюдателей.
- Карточки · [V02](<https://www.auric.or.kr/user/rdoc/DocRdoc.aspx?dn=337090&returnVal=RD_R>) (Аннотация)
- Связанные работы · [V01](<https://www.jstage.jst.go.jp/article/jaabe/15/2/15_209/_article>) (Разделы текста) · Методы · —
- Повторно использовать · — · Сравнить · 11 41

### 40 · Влияние отражения на лидерство зон

- **нужны данные** · — · Нет наблюдений на зеркальных парах.
- Условие · Видны и дверь, и окно. Менять только отражение, разнести группы
- Маршрут «люди» · Показывать отражённые версии разным участникам в случайном порядке.
- Основание вопроса · [perception.md](../ijs/perception.md#L67)
- Карточка вопроса · [Источник V01](<https://www.jstage.jst.go.jp/article/jaabe/15/2/15_209/_article>) · Abstract, внимание к окнам и дверям · Рассматривается внимание к проёмам и отражениям.
- Решение для опыта · Из цвета стекла нельзя вывести лидера внимания.
- Карточки · [V01](<https://www.jstage.jst.go.jp/article/jaabe/15/2/15_209/_article>) (Разделы текста)
- Связанные работы · — · Методы · —
- Повторно использовать · 39 · Сравнить · 41

### 41 · Свободный взгляд и поиск входа

- **нужны данные** · — · Нет двух заданий на поиск.
- Условие · Раздельные группы для взгляда и задания на поиск, известна правильная дверь
- Маршрут «люди» · Сравнить свободный просмотр и поиск входа на разных группах.
- Основание вопроса · [perception.md](../ijs/perception.md#L68)
- Дополнительный контекст · [Источник V01](<https://www.jstage.jst.go.jp/article/jaabe/15/2/15_209/_article>) · Abstract, внимание к проёмам · Исследование взгляда на фасад само по себе не даёт контроль поиска двери.
- Решение для опыта · Нужны два разных задания наблюдателям.
- Карточки · —
- Связанные работы · [V01](<https://www.jstage.jst.go.jp/article/jaabe/15/2/15_209/_article>) (Разделы текста), [X3](<https://www.sciencedirect.com/science/article/pii/S0001691825014404>) (Работа или статистика) · Методы · —
- Повторно использовать · 11 39 · Сравнить · 11 39 40

### 42 · Вклад графических слоёв в сложность

- **измерение** · [linework](../../tools/hybrid/fresh/synth/linework.mjs) · [boxes.delta, phase](../../tests/synthetic-linework.test.mjs) · [Опыт D73](d73.md) · Две фазы сетки, один штрих, без оценки восприятия.
- Условие · Слои отключаются независимо, заданы масштабы сетки и толщина штриха
- Маршрут «чертежи» · Удалять по одному графическому слою при неизменном масштабе.
- Основание вопроса · [perception.md](../ijs/perception.md#L69)
- Карточка вопроса · [Источник V06](<https://journal.uii.ac.id/jards/article/view/33070>) · Abstract, вклад слоёв · Сравнивается вклад графических слоёв в сложность.
- Решение для опыта · Удалять слои отдельно и проверять зависимость от сетки.
- Карточки · [V04](<https://journals.sagepub.com/doi/10.1177/00139169921972326>) (Аннотация), [V06](<https://journal.uii.ac.id/jards/article/view/33070>) (Аннотация), [X2](<https://www.mdpi.com/2504-3110/7/2/139>) (Работа или статистика)
- Связанные работы · — · Методы · [F042.2](<https://github.com/itingtsai/Facade_Layout_Compiler>) (Описание)
- Повторно использовать · 18 · Сравнить · 20 37 52 59

### 43 · Предпочтение средней сложности

- **нужны данные** · — · Нет рангов предпочтения.
- Условие · Тройки внутри семейства. Порядок сложности задают другие люди
- Маршрут «люди» · Заранее выбрать несколько уровней сложности в каждом стиле.
- Основание вопроса · [perception.md](../ijs/perception.md#L70)
- Карточка вопроса · [Источник V03](<https://open.metu.edu.tr/handle/11511/38195>) · Abstract, inverted U · Средняя сложность предпочиталась в конкретном наборе рисунков.
- Решение для опыта · Не переносить форму зависимости на новые дома.
- Карточки · [V03](<https://open.metu.edu.tr/handle/11511/38195>) (Аннотация), [T1](<https://avesis.gazi.edu.tr/yayin/c764d73a-2302-47ff-9bcd-662aefed6409/architecture-and-engineering-students-evaluations-of-house-facades-preference-complexity-and-impressiveness>) (Аннотация), [X5](<https://www.mdpi.com/1995-8692/17/2/10>) (Работа или статистика)
- Связанные работы · — · Методы · —
- Повторно использовать · 20 · Сравнить · 20 31 59

### 44 · Выбор практиков и будущих жильцов

- **нужны данные** · — · Нет независимых групп участников.
- Условие · Одни и те же пары и вопросы в обеих группах. Сохранить ничьи и неопределённость
- Маршрут «люди» · Сравнить предпочтения практиков и потенциальных жильцов на одних парах.
- Основание вопроса · [perception.md](../ijs/perception.md#L71)
- Карточка вопроса · [Источник EV02](<https://www.muni.cz/en/research/publications/1546442>) · Карточка публикации MUNI, группы · Сопоставляются оценки молодых архитекторов и других участников.
- Решение для опыта · Группы нельзя заменять одной геометрической оценкой.
- Карточки · [EV01](<https://journals.sagepub.com/doi/10.1177/0013916589213001>) (Аннотация), [EV02](<https://www.muni.cz/en/research/publications/1546442>) (Разделы текста), [EV04](<https://www.sciencedirect.com/science/article/abs/pii/S0169204698001091>) (Аннотация), [EV05](<https://portal.findresearcher.sdu.dk/en/publications/psychological-attributes-of-house-facades-a-graph-network-approac/>) (Аннотация), [EV07](<https://doi.org/10.1006/jevp.1996.0036>) (Аннотация), [EV08](<https://doi.org/10.1006/jevp.2000.0176>) (Разделы текста), [EV09](<https://journals.sagepub.com/doi/10.1177/1420326X12458513>) (Аннотация), [V09](<https://www.sciencedirect.com/science/article/abs/pii/S2210670719306559>) (Аннотация), [E4](<https://etheses.whiterose.ac.uk/id/eprint/25483/>) (Аннотация), [U5](<https://www.sciencedirect.com/science/article/pii/S0272494425002865>) (Работа или статистика)
- Связанные работы · [V10](<https://www.scielo.br/scielo.php?pid=S1678-86212021000400291&script=sci_arttext>) (Аннотация), [X1](<https://www.mdpi.com/2073-8994/12/9/1438>) (Работа или статистика), [V07](<https://etd.repository.ugm.ac.id/penelitian/detail/277172>) (Аннотация) · Методы · —
- Повторно использовать · — · Сравнить · 33 76

### 45 · Наличие по уровням

- **частично** · [decks](../../tools/hybrid/fresh/synth/decks.mjs) · [floor, area](../../tests/synthetic-decks.test.mjs) · [Опыт D70](d70.md) · Наличие настила по этажам, неизвестна граница участка.
- Условие · Полные уровни и участок, четыре сочетания наличия. Двор учитывается отдельно
- Маршрут «участок» · Не смешивать отсутствие в проекте и отсутствие на участке, вести уровни раздельно.
- Основание вопроса · [terraces.md](../ijs/terraces.md#L64)
- Карточка вопроса · [Источник W01](<https://www.jstage.jst.go.jp/article/aija/76/661/76_661_569/_pdf/-char/en#page=2>) · PDF с. 2, §1.3 · В наружные пространства включены также балконы и сады на крыше.
- Решение для опыта · Разделять уровни и явно определять состав выборки.
- Карточки · [W01](<https://www.jstage.jst.go.jp/article/aija/76/661/76_661_569/_pdf/-char/en>) (Разделы текста), [W05](<https://www.ssb.no/bygg-bolig-og-eiendom/bolig-og-boforhold/statistikk/boforhold-levekarsundersokelsen/>) (Статистика), [U3](<https://www2.census.gov/programs-surveys/soc/tables/time-series/chars/outdoorfeatures.pdf#page=3>) (Работа или статистика), [U4](<https://www.census.gov/construction/chars/interactive/index.html>) (Работа или статистика)
- Связанные работы · — · Методы · —
- Повторно использовать · 13 · Сравнить · 13 27 46 62

### 46 · Отдельные настилы и ориентация

- **частично** · [orientation](../../tools/hybrid/fresh/synth/orientation.mjs) · [plot.decks, azimuth, other](../../tests/synthetic-orientation.test.mjs) · [Опыт D79](d79.md) · Настилы при доме, нет отдельно стоящих.
- Условие · Генплан с севером. Для сравнения нужны две площадки с определимой ориентацией
- Маршрут «участок» · Разметить отдельно стоящие площадки и направления относительно жилых помещений.
- Основание вопроса · [terraces.md](../ijs/terraces.md#L65)
- Карточка вопроса · [Источник W06](<https://stud.epsilon.slu.se/5960/7/ekblad_g_130924.pdf#page=31>) · PDF с. 31, Malmö Garden · Допускается как место у дома, так и отдельная площадка в саду.
- Решение для опыта · Отсутствие примыкающей площадки не означает отсутствие места отдыха.
- Карточки · [W06](<https://stud.epsilon.slu.se/5960/7/ekblad_g_130924.pdf>) (Разделы текста)
- Связанные работы · [W09](<https://realdania.dk/projekter/mogens-lassens-eget-hus>) (Описание дома), [W01](<https://www.jstage.jst.go.jp/article/aija/76/661/76_661_569/_pdf/-char/en>) (Разделы текста) · Методы · —
- Повторно использовать · 13 · Сравнить · 13 45 62

### 47 · Вид на площадку и выход

- **частично** · [views](../../tools/hybrid/fresh/synth/views.mjs) · [views.deck, door, threshold](../../tests/synthetic-views.test.mjs) · [Опыт D81](d81.md) · Видимость настила и дверь, без проверки мебели и полного маршрута.
- Условие · Нужны ведомость открывания, проходы и остекление с видом
- Маршрут «чертежи» · Отдельно проверять вид, возможность пройти и место за порогом.
- Основание вопроса · [terraces.md](../ijs/terraces.md#L66)
- Карточка вопроса · [Источник JD01](<https://www.jstage.jst.go.jp/article/jila/78/5/78_477/_article/-char/en>) · Abstract, пространственная непрерывность садов · Изучается расположение садов при отдельно стоящих домах.
- Решение для опыта · Видимость и непосредственный выход проверять независимо.
- Карточки · [JD01](<https://www.jstage.jst.go.jp/article/jila/78/5/78_477/_article/-char/en>) (Разделы текста), [W04](<https://doc.ukdataservice.ac.uk/doc/6106/mrdoc/pdf/6106physical_survey_questionnaire.pdf>) (Руководство), [J1](<https://www.jstage.jst.go.jp/article/aija/77/672/77_672_351/_article/-char/en>) (Работа или статистика)
- Связанные работы · [W08](<https://realdania.dk/nyhedsoverblik/nyheder/2023/06/kender-du-typen-altsaa-typehuset>) (Описание дома) · Методы · —
- Повторно использовать · 13 · Сравнить · 14 27 50 85

### 48 · Продолжение стены и экран

- **частично** · [screens](../../tools/hybrid/fresh/synth/screens.mjs) · [screens, ratio, views.seat](../../tests/synthetic-screens.test.mjs) · [Опыт D82](d82.md) · Продолжение явной перегородки и видимость точки, без отзывов о приватности.
- Условие · Планы с экраном и без него, сопоставимая ориентация и отзывы о приватности
- Маршрут «люди» · Нужны границы экрана, продолжение стены и оценка приватности.
- Основание вопроса · [terraces.md](../ijs/terraces.md#L67)
- Карточка вопроса · [Источник W08](<https://realdania.dk/nyhedsoverblik/nyheder/2023/06/kender-du-typen-altsaa-typehuset>) · Realdania, фрагмент о комнатах и террасах · Описано продолжение пространства наружу с контактом с террасой.
- Решение для опыта · Проверка торца перегородки — наша операционализация.
- Карточки · [W08](<https://realdania.dk/nyhedsoverblik/nyheder/2023/06/kender-du-typen-altsaa-typehuset>) (Описание дома)
- Связанные работы · — · Методы · —
- Повторно использовать · 08 13 · Сравнить · 84

### 49 · Защищённое место для сидения

- **нужны данные** · — · Задана точка сидения, нет наблюдений за выбором места.
- Условие · Мебель, покрытие, путь, ход двери. Для фактического использования нужны сезоны
- Маршрут «люди» · Подтвердить назначение места для сидения по обстановке и использованию.
- Основание вопроса · [terraces.md](../ijs/terraces.md#L68)
- Карточка вопроса · [Источник W07](<https://www.oulu.fi/ark/projektit/tsa/kuvat/pientalot.pdf#page=28>) · PDF с. 28 и 42, интервью · Пользование террасой связано с конкретными потребностями и погодой.
- Решение для опыта · Место для сидения не подтверждает удобство защиты.
- Карточки · [W07](<https://www.oulu.fi/ark/projektit/tsa/kuvat/pientalot.pdf>) (Интервью)
- Связанные работы · — · Методы · —
- Повторно использовать · 13 · Сравнить · 12 15 16

### 50 · Назначение и доступ к площадке

- **нужны данные** · — · Нет сценариев пользования площадкой.
- Условие · Экспликация или интервью, несколько функций, маршрут и связи с комнатами
- Маршрут «люди» · Записывать несколько сценариев использования одной площадки.
- Основание вопроса · [terraces.md](../ijs/terraces.md#L69)
- Карточка вопроса · [Источник W09](<https://realdania.dk/projekter/mogens-lassens-eget-hus>) · Realdania, описание собственного дома Lassen · На участке описаны несколько террас и отдельно стоящее ателье.
- Решение для опыта · Из наличия настила не выводить назначение.
- Карточки · [W09](<https://realdania.dk/projekter/mogens-lassens-eget-hus>) (Описание дома), [W10](<https://www.jstage.jst.go.jp/article/urpr/4/0/4_71/_pdf>) (Разделы текста), [I1](<https://www.jstage.jst.go.jp/article/aija/86/785/86_2021/_article/-char/en>) (Аннотация)
- Связанные работы · [W03](<https://ucrisportal.univie.ac.at/en/publications/spending-time-in-the-garden-is-positively-associated-with-health-/>) (Аннотация) · Методы · —
- Повторно использовать · 10 13 · Сравнить · 16 27 47

### 51 · Повтор через один и два шага

- **измерение** · [openings](../../tools/hybrid/fresh/synth/openings.mjs) · [lag1, lag2](../../tests/synthetic-openings.test.mjs) · [Опыт D66](d66.md) · По простенкам, недостаточный ряд исключается.
- Условие · Для двух повторов по два шага нужны пять окон и положительный средний простенок
- Маршрут «чертежи» · Нужны длинные ряды для сравнения лага один и два при одном разбросе.
- Основание вопроса · [rhythm.md](../ijs/rhythm.md#L75)
- Карточка вопроса · [Источник RY12](<https://www.mdpi.com/2075-5309/14/5/1389>) · Abstract, многоквартирные дома Польши · Восприятие регулярности исследовали для разных схем композиции.
- Решение для опыта · Лаги один и два выбраны для расчёта, перенос на ИЖС требует проверки.
- Карточки · [RY12](<https://www.mdpi.com/2075-5309/14/5/1389>) (Аннотация)
- Связанные работы · [RY13](<https://link.springer.com/article/10.1007/s00004-025-00827-x>) (Разделы текста), [RY14](<https://www.emerald.com/arch/article/doi/10.1108/ARCH-04-2026-0295/1403817/Assessing-architectural-facade-character-from-line>) (Разделы текста) · Методы · —
- Повторно использовать · 03 · Сравнить · 03 31 52

### 52 · Пики проекций линий чертежа

- **измерение** · [linework](../../tools/hybrid/fresh/synth/linework.mjs) · [x.centres, edges, y.bands, repeat](../../tests/synthetic-linework.test.mjs) · [Опыт D73](d73.md) · Сравнение с известными осями, метод чувствителен к штриховке.
- Условие · Разделены пояса и переплёты, удалены подписи. Для повтора этажей нужны два уровня
- Маршрут «чертежи» · Сопоставить пики проекций с осями размеченных проёмов.
- Основание вопроса · [rhythm.md](../ijs/rhythm.md#L76)
- Карточка вопроса · [Источник RY13](<https://link.springer.com/article/10.1007/s00004-025-00827-x>) · Abstract, 245 композиций · Регулярность анализируется вычислительно на изображениях.
- Решение для опыта · Проекции линий сопоставлять с геометрией, не считать каждый пик окном.
- Карточки · [RY13](<https://link.springer.com/article/10.1007/s00004-025-00827-x>) (Разделы текста)
- Связанные работы · [RY14](<https://www.emerald.com/arch/article/doi/10.1108/ARCH-04-2026-0295/1403817/Assessing-architectural-facade-character-from-line>) (Разделы текста) · Методы · [D064.1](<https://onlinelibrary.wiley.com/doi/10.1111/cgf.12553>) (Аннотация)
- Повторно использовать · 03 18 · Сравнить · 01 02 03 37 42 51

### 53 · Проём и наружная рамка

- **измерение** · [details](../../tools/hybrid/fresh/synth/details.mjs) · [inner, outer, outerRatio](../../tests/synthetic-details.test.mjs) · [Опыт D72](d72.md) · Габариты на прямоугольных проёмах, без арочного завершения.
- Условие · Оба контура, масштаб и функция. У арки выделить прямоугольную часть
- Маршрут «чертежи» · Измерить по отдельности проём и внешнюю границу обрамления.
- Основание вопроса · [rhythm.md](../ijs/rhythm.md#L77)
- Карточка вопроса · [Источник R1](<https://odnt-tver.ru/%D0%BD%D0%B5%D0%BC%D0%B0%D1%82%D0%B5%D1%80%D0%B8%D0%B0%D0%BB%D1%8C%D0%BD%D0%BE%D0%B5-%D0%BD%D0%B0%D1%81%D0%BB%D0%B5%D0%B4%D0%B8%D0%B5/%D0%BE%D0%B1%D1%8A%D0%B5%D0%BA%D1%82-%D0%BE%D1%81%D0%BE%D0%B1%D0%B5%D0%BD%D0%BD%D0%BE%D1%81%D1%82%D0%B8-%D0%B0%D1%80%D1%85%D0%B8%D1%82%D0%B5%D0%BA%D1%82%D1%83%D1%80%D0%BD%D0%BE%D0%B9-%D0%B4%D0%BE/>) · ОДНТ Тверь, описание реконструкции наличников · Деталь имеет собственное оформление вокруг окна.
- Решение для опыта · Измерять проём и наружную границу отдельно.
- Карточки · [R1](<https://odnt-tver.ru/%D0%BD%D0%B5%D0%BC%D0%B0%D1%82%D0%B5%D1%80%D0%B8%D0%B0%D0%BB%D1%8C%D0%BD%D0%BE%D0%B5-%D0%BD%D0%B0%D1%81%D0%BB%D0%B5%D0%B4%D0%B8%D0%B5/%D0%BE%D0%B1%D1%8A%D0%B5%D0%BA%D1%82-%D0%BE%D1%81%D0%BE%D0%B1%D0%B5%D0%BD%D0%BD%D0%BE%D1%81%D1%82%D0%B8-%D0%B0%D1%80%D1%85%D0%B8%D1%82%D0%B5%D0%BA%D1%82%D1%83%D1%80%D0%BD%D0%BE%D0%B9-%D0%B4%D0%BE/>) (Описание или архив)
- Связанные работы · [RY05](<https://dergipark.org.tr/tr/download/article-file/28468>) (Разделы текста), [RY07](<https://repositorio.ensinolusofona.pt/bitstream/10437.1/13580/1/Disserta%C3%A7%C3%A3o%20Mestrado%20MIA%20Rui%20Silva%20RECIL.pdf>) (Разделы текста) · Методы · —
- Повторно использовать · 05 18 · Сравнить · 05 18 30

### 54 · Число и размер окон по ориентациям

- **измерение** · [orientation](../../tools/hybrid/fresh/synth/orientation.mjs) · [plot.front, density, sectors](../../tests/synthetic-orientation.test.mjs) · [Опыт D79](d79.md) · Азимут задан, без вывода о влиянии климата и соседей.
- Условие · Известны север, соседи и комнаты. Пустая сторона даёт ноль окон без медианы
- Маршрут «участок» · Нужен проверенный север и расчёт по всем сторонам дома.
- Основание вопроса · [rhythm.md](../ijs/rhythm.md#L78)
- Карточка вопроса · [Источник RY06](<https://dergipark.org.tr/en/download/article-file/795930#page=2>) · PDF с. 2, Kuzeye bakan pencereler · В обзоре отдельно описаны малые окна северной стороны.
- Решение для опыта · Считать по азимутам без обязательного уменьшения окон.
- Карточки · [RY06](<https://dergipark.org.tr/en/download/article-file/795930>) (Разделы текста), [P1](<https://www.mdpi.com/1996-1073/17/10/2360>) (Расчёт), [J3](<https://www.jstage.jst.go.jp/article/aija/73/629/73_629_1643/_article/-char/en>) (Работа или статистика)
- Связанные работы · [RY08](<https://www.mdpi.com/2075-5309/14/7/1938>) (Разделы текста) · Методы · —
- Повторно использовать · 06 · Сравнить · 06 61 82

### 55 · Пропорция и смещение окна

- **частично** · [proportions](../../tools/hybrid/fresh/synth/proportions.mjs) · [ratio, shift, centerHeight, preserve](../../tests/synthetic-proportions.test.mjs) · [Опыт D96](d96.md) · Четыре пропорции, три смещения, площадь стекла или проёма и свет от неба. Нет оценок людей.
- Условие · Полный набор сочетаний. Оценивать фасад и считать освещение раздельно
- Маршрут «люди» · Сравнить освещение при фиксированной площади и изменённых пропорциях.
- Основание вопроса · [rhythm.md](../ijs/rhythm.md#L79)
- Дополнительный контекст · [Источник RY15](<https://eprints.science-line.com/id/eprint/1046/>) · Abstract, шесть фасадов и 16 точек · При одной площади менялись и форма, и положение окна, свет измеряли отдельно.
- Решение для опыта · Развести смещение и отношение сторон в полном переборе.
- Карточки · —
- Связанные работы · [RY15](<https://eprints.science-line.com/id/eprint/1046/>) (Аннотация) · Методы · —
- Повторно использовать · 05 07 · Сравнить · 23 83

### 56 · Окно относительно оси пролёта и конька

- **измерение** · [composition](../../tools/hybrid/fresh/synth/composition.mjs) · [gable.fromCentre, ridgeAt](../../tests/synthetic-composition.test.mjs) · [Опыт D67](d67.md) · Только вершина внутри ребра.
- Условие · Вершина смещена относительно середины пролёта. Нужен вид без перспективы
- Маршрут «чертежи» · Сопоставить ось пролёта, фронтона и окна до выбора опорной оси.
- Основание вопроса · [rhythm.md](../ijs/rhythm.md#L80)
- Дополнительный контекст · [Источник RY01](<https://www.jstage.jst.go.jp/article/aija/75/652/75_652_1615/_pdf#page=1>) · PDF с. 1, постановка о форме крыши · Авторы различают положение конька, карнизы и уклон.
- Решение для опыта · Совпадение с окном проверять отдельно от центра пролёта.
- Карточки · —
- Связанные работы · [RY01](<https://www.jstage.jst.go.jp/article/aija/75/652/75_652_1615/_pdf>) (Разделы текста) · Методы · —
- Повторно использовать · 34 · Сравнить · 34 63

### 57 · Асимметрия и излом скатов

- **измерение** · [roofview](../../tools/hybrid/fresh/synth/roofview.mjs) · [roofSection, ridgeAt, fold, breakRun](../../tests/synthetic-roofview.test.mjs) · [Опыт D74](d74.md) · Двускатная крыша основного объёма с одинаковой отметкой карнизов.
- Условие · Профиль крыши в разрезе или модели, уклоны и концы карниза
- Маршрут «чертежи» · Отметить излом и разные уклоны, сравнить в рамках одного типа крыши.
- Основание вопроса · [rhythm.md](../ijs/rhythm.md#L81)
- Карточка вопроса · [Источник RY01](<https://www.jstage.jst.go.jp/article/aija/75/652/75_652_1615/_pdf#page=1>) · PDF с. 1, ridge и pitch · Рассматриваются преобразования исходной формы крыши.
- Решение для опыта · Смещение вершины и перелом ската — разные параметры.
- Карточки · [RY01](<https://www.jstage.jst.go.jp/article/aija/75/652/75_652_1615/_pdf>) (Разделы текста), [T2](<https://iconarp.ktun.edu.tr/index.php/iconarp/article/view/595>) (Аннотация)
- Связанные работы · — · Методы · —
- Повторно использовать · 17 · Сравнить · 17 36

### 58 · Смена ритма у границы объёма или комнаты

- **измерение** · [boundaries](../../tools/hybrid/fresh/synth/boundaries.mjs) · [steps.excess, stepDelta, eavesDelta](../../tests/synthetic-boundaries.test.mjs) · [Опыт D83](d83.md) · Размеченные зоны, углы и перепад края кровли, без вывода о причине.
- Условие · Границы размечены независимо от шага окон, есть карнизы и деление на комнаты
- Маршрут «чертежи» · Сопоставить сбои ритма с независимыми границами комнат и выступов.
- Основание вопроса · [rhythm.md](../ijs/rhythm.md#L82)
- Карточка вопроса · [Источник RY02](<https://www.jstage.jst.go.jp/article/aija/65/537/65_KJ00004225763/_article/-char/en>) · Abstract, outside volumes and inside rooms · Членение объёмов сопоставляют с устройством комнат.
- Решение для опыта · Не выводить границы комнат из шага окон.
- Карточки · [RY02](<https://www.jstage.jst.go.jp/article/aija/65/537/65_KJ00004225763/_article/-char/en>) (Аннотация), [G07](<https://journals.sagepub.com/doi/10.1068/b080295>) (Аннотация)
- Связанные работы · [RY04](<https://www.jstage.jst.go.jp/article/aija/77/672/77_672_257/_article/-char/en>) (Аннотация), [RY11](<https://www.sintef.no/globalassets/project/gjenreist/gjenreist-mulighetsstudie.pdf>) (Разделы текста) · Методы · [D064.1](<https://onlinelibrary.wiley.com/doi/10.1111/cgf.12553>) (Аннотация)
- Повторно использовать · 03 17 · Сравнить · 68 69

### 59 · Вклад фактуры в сложность

- **частично** · [finishes](../../tools/hybrid/fresh/synth/finishes.mjs) · [texture](../../tests/synthetic-finishes.test.mjs) · [Опыт D71](d71.md) · Парные изображения, средняя яркость зависит от рисунка, восприятие сложности не проверено.
- Условие · Простая и сложная раскладки с фактурой и без, одинаковые цвет и масштаб
- Маршрут «люди» · Сравнить одинаковую геометрию с фактурой и без неё.
- Основание вопроса · [rhythm.md](../ijs/rhythm.md#L83)
- Дополнительный контекст · [Источник RY03](<https://www.jstage.jst.go.jp/article/aija/91/845/91_1788/_article/-char/en>) · Abstract, surface characters · Упрощение формы сосуществует с разнообразием фактур.
- Решение для опыта · Сравнить одну геометрию с рисунком и без него.
- Карточки · —
- Связанные работы · [RY03](<https://www.jstage.jst.go.jp/article/aija/91/845/91_1788/_article/-char/en>) (Аннотация), [RY09](<https://www.diva-portal.org/smash/get/diva2%3A497803/FULLTEXT09.pdf>) (Разделы текста) · Методы · —
- Повторно использовать · 19 20 · Сравнить · 19 20 33 42 43

### 60 · Локальный выступ или сдвиг этажа

- **частично** · [wings](../../tools/hybrid/fresh/synth/wings.mjs) · [storeys.pts, blocks.pts](../../tests/synthetic-wings.test.mjs) · [Опыт D69](d69.md) · Разный контур этажей без сдвига верхнего блока.
- Условие · Совмещённые планы смежных этажей и разрез, отделены свесы и балконы
- Маршрут «чертежи» · Привязать смещение этажей к планам обоих уровней.
- Основание вопроса · [massing.md](../ijs/massing.md#L72)
- Карточка вопроса · [Источник M02](<https://dergipark.org.tr/tr/pub/joiss/article/323612>) · Öz, 112 домов Ушака · Обследование различает выступы и выступающие этажи.
- Решение для опыта · Не кодировать сдвиг всего этажа как локальное крыло.
- Карточки · [M02](<https://dergipark.org.tr/tr/pub/joiss/article/323612>) (Аннотация), [M03](<https://dergipark.org.tr/en/pub/ijeased/article/822938>) (Аннотация)
- Связанные работы · [M01](<https://dergipark.org.tr/tr/download/article-file/3147655>) (Разделы текста), [M04](<https://dergipark.org.tr/tr/download/article-file/152487>) (Разделы текста), [M05](<https://dergipark.org.tr/en/download/article-file/638026>) (Разделы текста), [M06](<https://dergipark.org.tr/tr/download/article-file/745720>) (Разделы текста) · Методы · —
- Повторно использовать · — · Сравнить · 62 65

### 61 · Остекление граней выступа

- **измерение** · [wings](../../tools/hybrid/fresh/synth/wings.mjs) · [blocks.walls, metrics.blocks](../../tests/synthetic-wings.test.mjs) · [Опыт D69](d69.md) · Для заданных крыльев без распознавания эркера по чертежу.
- Условие · Замкнутый выступ, функция комнаты, доступные грани и примыкания
- Маршрут «чертежи» · Выделять грани эркера по плану до измерения остекления.
- Основание вопроса · [massing.md](../ijs/massing.md#L73)
- Карточка вопроса · [Источник M04](<https://dergipark.org.tr/tr/download/article-file/152487#page=2>) · PDF с. 2, Oda Cumbası · Описано остекление трёх сторон выступа.
- Решение для опыта · Считать проёмы отдельно на каждой грани.
- Карточки · [M04](<https://dergipark.org.tr/tr/download/article-file/152487>) (Разделы текста), [E3](<https://ideal-homes.gre.ac.uk/case-studies/danson-estate/3.html>) (Описание или архив)
- Связанные работы · [M01](<https://dergipark.org.tr/tr/download/article-file/3147655>) (Разделы текста), [M03](<https://dergipark.org.tr/en/pub/ijeased/article/822938>) (Аннотация) · Методы · —
- Повторно использовать · 06 60 · Сравнить · 54 79

### 62 · Выступ и балкон

- **измерение** · [projection](../../tools/hybrid/fresh/synth/projection.mjs) · [bay, decks, pairs.plan, pairs.elevation](../../tests/synthetic-projection.test.mjs) · [Опыт D91](d91.md) · Крылья и гранёный выступ, прямоугольный балкон, без огибания.
- Условие · Есть оба элемента с координатами, отметками и всеми затронутыми сторонами
- Маршрут «чертежи» · Проверять совпадение контура выступа и балкона в плане и на виде.
- Основание вопроса · [massing.md](../ijs/massing.md#L74)
- Карточка вопроса · [Источник M01](<https://dergipark.org.tr/tr/download/article-file/3147655>) · Классификация фасадов Самсуна, çıkmalı-balkonlu · Среди вариантов выделены фасады с выступом и балконом.
- Решение для опыта · Совместное наличие не устанавливает взаимное положение.
- Карточки · [M01](<https://dergipark.org.tr/tr/download/article-file/3147655>) (Разделы текста)
- Связанные работы · [M02](<https://dergipark.org.tr/tr/pub/joiss/article/323612>) (Аннотация) · Методы · —
- Повторно использовать · 60 · Сравнить · 45 46 60

### 63 · Фронтон относительно выступа, двери и стены

- **измерение** · [pediment](../../tools/hybrid/fresh/synth/pediment.mjs) · [pediments, ridgeLock, ridgeAt](../../tests/synthetic-pediment.test.mjs) · [ridge-lock](../../tools/hybrid/fresh/synth/ridge-lock.mjs) · [Проверка сборки](../../tests/synthetic-ridge-lock.test.mjs) · [Опыт D90](d90.md) · Физический фронтон, дверь, пристроенное крыло и стена, без декоративного фронтона.
- Условие · Сопоставляемые оси разделены. Отметить декоративный фронтон отдельно
- Маршрут «чертежи» · Сопоставить ось фронтона с дверью, крылом и всей стеной.
- Основание вопроса · [massing.md](../ijs/massing.md#L75)
- Дополнительный контекст · [Источник M01](<https://dergipark.org.tr/tr/download/article-file/3147655#page=5>) · PDF с. 5, двери под выступами · Зафиксированы выступы и балконы над дверями.
- Решение для опыта · Сверять оси выступа, двери и конька раздельно.
- Карточки · [M05](<https://dergipark.org.tr/en/download/article-file/638026>) (Разделы текста)
- Связанные работы · [M01](<https://dergipark.org.tr/tr/download/article-file/3147655>) (Разделы текста) · Методы · —
- Повторно использовать · 09 17 60 · Сравнить · 34 56

### 64 · Ниша, разрыв между крыльями или двор

- **измерение** · [recesses](../../tools/hybrid/fresh/synth/recesses.mjs) · [recess, mouth, depth, covered, doors, crossings](../../tests/synthetic-recesses.test.mjs) · [Опыт D87](d87.md) · Участки между оболочкой и контуром этажа, только явные переходы по веранде, функция по форме не выводится.
- Условие · Различимы углы, перекрытие, дверь и путь через углубление
- Маршрут «чертежи» · Различить нишу и двор по обходу контура на плане.
- Основание вопроса · [massing.md](../ijs/massing.md#L76)
- Карточка вопроса · [Источник M07](<https://www.jstage.jst.go.jp/article/aija/62/493/62_KJ00004221980/_article/-char/en>) · Abstract, 605 пространств в 152 домах · Типология учитывает соседние пространства и функцию.
- Решение для опыта · Геометрия выреза ограничивается измерением контура.
- Карточки · [M06](<https://dergipark.org.tr/tr/download/article-file/745720>) (Разделы текста), [M07](<https://www.jstage.jst.go.jp/article/aija/62/493/62_KJ00004221980/_article/-char/en>) (Аннотация), [J2](<https://www.jstage.jst.go.jp/article/aija/77/673/77_535/_article/-char/en>) (Работа или статистика), [F3](<https://www.jstage.jst.go.jp/article/irspsd/12/1/12_6/_html/-char/en>) (Работа или статистика)
- Связанные работы · [M08](<https://www.jstage.jst.go.jp/article/aija/62/497/62_KJ00004222154/_article/-char/ja>) (Аннотация) · Методы · —
- Повторно использовать · — · Сравнить · 08 09 13

### 65 · Открытый низ под этажом

- **нужны данные** · — · Нет открытого низа и оценок.
- Условие · Планы, опоры и разрез. Разделить замысел и использование по датированному опросу
- Маршрут «люди» · Отметить проход под верхним этажом и проверить читаемость людьми.
- Основание вопроса · [massing.md](../ijs/massing.md#L77)
- Карточка вопроса · [Источник M09](<https://www.jstage.jst.go.jp/article/aija/64/522/64_KJ00004225511/_article/-char/ja>) · Abstract, pilotis-type detached housing in Okinawa · Рассматриваются дома с открытым низом на опорах.
- Решение для опыта · Не приравнивать навес к жилому этажу.
- Карточки · [M09](<https://www.jstage.jst.go.jp/article/aija/64/522/64_KJ00004225511/_article/-char/ja>) (Аннотация), [M10](<https://www.jstage.jst.go.jp/article/aija/78/684/78_355/_article/-char/ja/>) (Аннотация)
- Связанные работы · — · Методы · —
- Повторно использовать · 60 · Сравнить · 16 60

### 66 · Связность пристройки

- **измерение** · [wing-links](../../tools/hybrid/fresh/synth/wing-links.mjs) · [sightlines.joins, passageSize, compareWingLinks](../../tests/synthetic-wing-links.test.mjs) · [core](../../tools/hybrid/fresh/synth/core.mjs) · [Проверка сборки](../../tests/synthetic-join-demo.test.mjs) · [Опыт D89](d89.md) · Прямые проходы и сквозные веранды, без восстановления маршрутов по земле.
- Условие · Планы до и после, общие стены, проходы и наружный обход
- Маршрут «чертежи» · Сравнить число прямых переходов в двух состояниях одного плана.
- Основание вопроса · [massing.md](../ijs/massing.md#L78)
- Карточка вопроса · [Источник M11](<https://www.jstage.jst.go.jp/article/aija/66/547/66_KJ00004226362/_article/-char/en>) · Abstract, arrangement and connection · В анализе расширений разделены расположение объёмов и их связи.
- Решение для опыта · Считать проёмы на стыке независимо от наружных маршрутов.
- Карточки · [RY11](<https://www.sintef.no/globalassets/project/gjenreist/gjenreist-mulighetsstudie.pdf>) (Разделы текста), [M11](<https://www.jstage.jst.go.jp/article/aija/66/547/66_KJ00004226362/_article/-char/en>) (Аннотация), [M14](<https://ir.uitm.edu.my/29774/2/29774.pdf>) (Разделы текста), [M16](<https://byggogbevar.no/media/6554/orkdal-byggeskikksveileder.pdf>) (Руководство), [G08](<https://journals.sagepub.com/doi/10.1068/b140323>) (Аннотация)
- Связанные работы · — · Методы · [G016.1](<https://course.khoury.northeastern.edu/cs5150f13/readings/muller_buildings.pdf#page=1>) (Разделы)
- Повторно использовать · — · Сравнить · 14 67 68

### 67 · Главный объём и предпочтение

- **нужны данные** · — · Нет оценок иерархии масс.
- Условие · Четыре сочетания отступа и высоты конька с одной площадью и отделкой
- Маршрут «люди» · Независимо спросить о доминирующем объёме и предпочтении.
- Основание вопроса · [massing.md](../ijs/massing.md#L79)
- Карточка вопроса · [Источник M15](<https://www.warwickdc.gov.uk/download/downloads/id/4782/residential_design_guide.pdf#page=20>) · Warwick, PDF с. 20, set backs · Отступы стены и конька предлагаются для подчинённости пристройки.
- Решение для опыта · Без оценок нельзя подтвердить, какой объём видят главным.
- Карточки · [M15](<https://www.warwickdc.gov.uk/download/downloads/id/4782/residential_design_guide.pdf>) (Руководство)
- Связанные работы · [M16](<https://byggogbevar.no/media/6554/orkdal-byggeskikksveileder.pdf>) (Руководство) · Методы · —
- Повторно использовать · 17 · Сравнить · 36 66

### 68 · Сохранность осей при расширении

- **измерение** · [wings](../../tools/hybrid/fresh/synth/wings.mjs) · [keep, fixed](../../tests/synthetic-wings.test.mjs) · [Опыт D69](d69.md) · Оси вне стены примыкания, одинаковый контур исходного дома.
- Условие · Совмещаемые старые и новые виды, неизменные углы и метки закрытых проёмов
- Маршрут «чертежи» · Совместить старую и новую часть по неизменным осям и проверить сдвиг.
- Основание вопроса · [massing.md](../ijs/massing.md#L80)
- Карточка вопроса · [Источник V08](<https://pdfs.semanticscholar.org/e20e/fa489b0088a21ac19fa158cd82c80d04bf26.pdf>) · Abstract, 30 перестроенных домов Shah Alam · Сравнивались изменения рядных домов.
- Решение для опыта · Проверка осей до и после пристройки — отдельный опыт.
- Карточки · [V08](<https://pdfs.semanticscholar.org/e20e/fa489b0088a21ac19fa158cd82c80d04bf26.pdf>) (Разделы текста), [M13](<https://www.ucl.ac.uk/bartlett/architecture/sites/bartlett/files/50.13_clapham_common_to_lavender_hill.pdf>) (Разделы текста), [G04](<https://repositorio.iscte-iul.pt/server/api/core/bitstreams/eb7a39b8-b52f-4796-9bc9-ca0b61d073fe/content>) (Разделы текста)
- Связанные работы · [M16](<https://byggogbevar.no/media/6554/orkdal-byggeskikksveileder.pdf>) (Руководство) · Методы · [G011.1](<https://cennser.org/IJCVSP/finalPaper/060104.pdf#page=1>) (Аннотация)
- Повторно использовать · 66 · Сравнить · 01 58 66

### 69 · Сетка стены или отдельных комнат

- **измерение** · [spacing](../../tools/hybrid/fresh/synth/spacing.mjs) · [spacing.wall, floor, mode, reference](../../tests/synthetic-spacing.test.mjs) · [Опыт D84](d84.md) · Одинаковые размеры и число окон, явные зоны, контрольные оси синтетические.
- Условие · Планы с комнатами, одинаковое число окон, выделены эркеры, новые дома для проверки
- Маршрут «метод» · Сравнить сетку комнаты и стены при одном плане и бюджете попыток.
- Основание вопроса · [grammars.md](../ijs/grammars.md#L78)
- Карточка вопроса · [Источник G02](<https://www.az.itu.edu.tr/jfa/article/view/312>) · Abstract, фасады Мосула · Грамматика использует топологические и размерные связи элементов.
- Решение для опыта · Сравнить сетку целой стены и сетки зон.
- Карточки · [G02](<https://www.az.itu.edu.tr/jfa/article/view/312>) (Разделы текста), [G03](<https://polen.itu.edu.tr/items/badf9f35-ed9f-4d0e-8504-34fe0e68c27f>) (Аннотация), [G10](<https://journals.sagepub.com/doi/10.1068/b230443>) (Аннотация), [G11](<https://journals.sagepub.com/doi/10.1177/0265813515600442>) (Аннотация), [R2](<https://projectbaikal.com/index.php/pb/ru/article/download/595/1924#page=1>) (Описание или архив)
- Связанные работы · [G01](<https://cumincades.scix.net/pdfs/sigradi2008_089.content.pdf>) (Разделы текста) · Методы · [A002.1](<https://pure.kaist.ac.kr/en/publications/form-style-and-function-a-constraint-based-generative-system-for-/>) (Аннотация), [D064.1](<https://onlinelibrary.wiley.com/doi/10.1111/cgf.12553>) (Аннотация)
- Повторно использовать · 03 · Сравнить · 01 58

### 70 · Зазор после добавления декора

- **измерение** · [details](../../tools/hybrid/fresh/synth/details.mjs) · [edge, gaps, validateDetails](../../tests/synthetic-details.test.mjs) · [Опыт D72](d72.md) · Расстояния в плоскости стены по габаритам, отказы для препятствий, без расчёта крепежа.
- Условие · Известны внешний контур, сосед и крайняя полоса, одинаковый порядок наложения
- Маршрут «чертежи» · Проверить зазоры до и после обрамления для одной раскладки.
- Основание вопроса · [grammars.md](../ijs/grammars.md#L79)
- Дополнительный контекст · [Источник G01](<https://cumincades.scix.net/pdfs/sigradi2008_089.content.pdf#page=3>) · PDF с. 3, рис. 4–5 · Грамматику строят по каталогу элементов девяти фасадов.
- Решение для опыта · Проверять просвет после добавления детали, численная граница локальна.
- Карточки · —
- Связанные работы · [G01](<https://cumincades.scix.net/pdfs/sigradi2008_089.content.pdf>) (Разделы текста), [G02](<https://www.az.itu.edu.tr/jfa/article/view/312>) (Разделы текста) · Методы · [G016.1](<https://course.khoury.northeastern.edu/cs5150f13/readings/muller_buildings.pdf#page=1>) (Разделы)
- Повторно использовать · 18 · Сравнить · 18 72 73

### 71 · Один способ оформления или локальные варианты

- **частично** · [casing](../../tools/hybrid/fresh/synth/casing.mjs) · [casingFit.scope, changed](../../tests/synthetic-casing.test.mjs) · [Опыт D85](d85.md) · Сравнение четырёх масштабов замены наличников без оценки согласованности людьми.
- Условие · Одно задание, несколько масштабов повтора, оценки согласованности и число нарушений
- Маршрут «метод» · При одном плане сравнить локальные исключения с единым оформлением.
- Основание вопроса · [grammars.md](../ijs/grammars.md#L80)
- Дополнительный контекст · [Источник G04](<https://repositorio.iscte-iul.pt/server/api/core/bitstreams/eb7a39b8-b52f-4796-9bc9-ca0b61d073fe/content#page=1>) · PDF с. 1, transformation grammar · Преобразования допускают альтернативы для жителей.
- Решение для опыта · Уровень замены обрамления — наша гипотеза, не ответ жителей.
- Карточки · —
- Связанные работы · [G01](<https://cumincades.scix.net/pdfs/sigradi2008_089.content.pdf>) (Разделы текста), [G04](<https://repositorio.iscte-iul.pt/server/api/core/bitstreams/eb7a39b8-b52f-4796-9bc9-ca0b61d073fe/content>) (Разделы текста) · Методы · [G011.1](<https://cennser.org/IJCVSP/finalPaper/060104.pdf#page=1>) (Аннотация)
- Повторно использовать · 18 · Сравнить · 22 28 73

### 72 · Окончание полос отделки

- **частично** · [finishes](../../tools/hybrid/fresh/synth/finishes.mjs) · [ends, behind](../../tests/synthetic-finishes.test.mjs) · [Опыт D71](d71.md) · Два боковых конца и проход за рамой, без полной грамматики слоёв.
- Условие · Слои с известной очерёдностью. Разметить обрыв и проход за рамой
- Маршрут «чертежи» · Отмечать окончание полосы на углу, у проёма или при смене материала.
- Основание вопроса · [grammars.md](../ijs/grammars.md#L81)
- Дополнительный контекст · [Источник G01](<https://cumincades.scix.net/pdfs/sigradi2008_089.content.pdf#page=3>) · PDF с. 3, рис. 5 · Для композиции документируют элементы конкретного фасада.
- Решение для опыта · Положение стыка отделки относительно рамы проверять явно.
- Карточки · —
- Связанные работы · [G01](<https://cumincades.scix.net/pdfs/sigradi2008_089.content.pdf>) (Разделы текста), [G04](<https://repositorio.iscte-iul.pt/server/api/core/bitstreams/eb7a39b8-b52f-4796-9bc9-ca0b61d073fe/content>) (Разделы текста) · Методы · [G016.1](<https://course.khoury.northeastern.edu/cs5150f13/readings/muller_buildings.pdf#page=1>) (Разделы)
- Повторно использовать · 19 · Сравнить · 19 70

### 73 · Допустимость оформления на заданных осях

- **измерение** · [casing](../../tools/hybrid/fresh/synth/casing.mjs) · [fixed, casingFit.allowed, fallback, failures](../../tests/synthetic-casing.test.mjs) · [Опыт D85](d85.md) · Только явный каталог наличников и разметка комнат, поиск без гарантии оптимума.
- Условие · Неизменные проёмы, известны функция комнаты и набор правил, сохранены отказы
- Маршрут «метод» · Проверять, остаётся ли место для деталей при жёстко заданных осях.
- Основание вопроса · [grammars.md](../ijs/grammars.md#L82)
- Дополнительный контекст · [Источник G02](<https://www.az.itu.edu.tr/jfa/article/view/312>) · Abstract, dimensional restrictions · Отношения между элементами включают размерные ограничения.
- Решение для опыта · При фиксированных осях отбрасывать конфликтующее оформление.
- Карточки · —
- Связанные работы · [G02](<https://www.az.itu.edu.tr/jfa/article/view/312>) (Разделы текста), [G03](<https://polen.itu.edu.tr/items/badf9f35-ed9f-4d0e-8504-34fe0e68c27f>) (Аннотация) · Методы · [C028.1](<https://arxiv.org/abs/2504.13178>) (Аннотация), [E073.1](<https://pagesperso.ls2n.fr/~jermann-c/dw/_telech.php?pdf=jh-sac08gcr.pdf#page=1>) (Фрагмент)
- Повторно использовать · 18 70 · Сравнить · 70 71 75

### 74 · Сквозная ось через дом

- **измерение** · [sightlines](../../tools/hybrid/fresh/synth/sightlines.mjs) · [sightlines.partitions, joins, goal](../../tests/synthetic-sightlines.test.mjs) · [Опыт D78](d78.md) · Один этаж, ось без толщины, проёмы без переплёта, приватность не выводится.
- Условие · Противоположные стены, внутренние перегородки и двери. Проверить свободную линию
- Маршрут «чертежи» · Нужна общая система координат противоположных сторон и план проходов.
- Основание вопроса · [grammars.md](../ijs/grammars.md#L83)
- Карточка вопроса · [Источник G06](<https://users.metu.edu.tr/baykan/arch586/Readings/Layout/Stiny-Mitchell.pdf#page=10>) · PDF с. 10, parallel wall segments · Окна параллельных участков добавляются согласованно.
- Решение для опыта · Соосность не гарантирует открытый луч через перегородки.
- Карточки · [G06](<https://users.metu.edu.tr/baykan/arch586/Readings/Layout/Stiny-Mitchell.pdf>) (Разделы текста)
- Связанные работы · — · Методы · —
- Повторно использовать · — · Сравнить · 01 08 84

### 75 · Покрытие заданий и уникальность вариантов

- **частично** · [shortlist](../../tools/hybrid/fresh/synth/shortlist.mjs) · [seeds, varyProfile, adaptArea, minDifference](../../tests/synthetic-shortlist.test.mjs) · [Опыт D97](d97.md) · Уникальность масок окон в конечном пуле, без сравнения всех форм дома.
- Условие · Зафиксированы задания, бюджет попыток, отказы и правило равенства геометрии
- Маршрут «метод» · В знаменателе оставить все задания, отдельно считать отказы и повторы.
- Основание вопроса · [grammars.md](../ijs/grammars.md#L84)
- Карточка вопроса · [Источник G09](<https://dspace.mit.edu/entities/publication/0a3d3098-028d-4b8b-a280-b80c19b1a345>) · MIT, Abstract, heuristics · Поиск сопоставляет описание текущего и желаемого дома.
- Решение для опыта · Проверять достижимость при фиксированном бюджете отдельно от отбора.
- Карточки · [G01](<https://cumincades.scix.net/pdfs/sigradi2008_089.content.pdf>) (Разделы текста), [G09](<https://dspace.mit.edu/entities/publication/0a3d3098-028d-4b8b-a280-b80c19b1a345>) (Аннотация)
- Связанные работы · [G08](<https://journals.sagepub.com/doi/10.1068/b140323>) (Аннотация) · Методы · [G035.1](<https://arxiv.org/abs/1902.00703>) (Аннотация), [D094.1](<https://arxiv.org/abs/2204.03822>) (Аннотация)
- Повторно использовать · — · Сравнить · 73 77

### 76 · Узнаваемость стиля с цветом и без

- **нужны данные** · — · Нет распознавания стиля людьми.
- Условие · Независимая разметка стиля и другие бюро. Принимать смешанный и неуверенный ответ
- Маршрут «люди» · Проверить узнаваемость стиля до и после удаления цвета.
- Основание вопроса · [grammars.md](../ijs/grammars.md#L85)
- Дополнительный контекст · [Источник G13](<https://discovery.ucl.ac.uk/id/eprint/10051005/>) · UCL, Abstract, qualitative method · Для разных языков форм применены анкеты и анализ параметров.
- Решение для опыта · Без наблюдателей узнаваемость не измерена.
- Карточки · [RY09](<https://www.diva-portal.org/smash/get/diva2%3A497803/FULLTEXT09.pdf>) (Разделы текста), [G05](<https://ecaade.org/current/wp-content/uploads/2021/08/eCAADe2021_volume2_with_cover.pdf>) (Разделы текста), [G14](<https://journals.sagepub.com/doi/10.1177/14780771241229860>) (Аннотация)
- Связанные работы · [G13](<https://discovery.ucl.ac.uk/id/eprint/10051005/>) (Аннотация) · Методы · —
- Повторно использовать · — · Сравнить · 33 44 77

### 77 · Сохранение задания при смене стиля

- **измерение** · [restyle](../../tools/hybrid/fresh/synth/restyle.mjs) · [STYLE_KEYS, fixed, styleDiff](../../tests/synthetic-restyle.test.mjs) · [Опыт D95](d95.md) · Оформление задаётся параметрами, без интерпретации стиля по тексту.
- Условие · Один план, разные запросы, выделены несовместимые условия и обязательные проёмы
- Маршрут «метод» · Сравнить сохранение проёмов и задания при смене оформления.
- Основание вопроса · [grammars.md](../ijs/grammars.md#L86)
- Дополнительный контекст · [Источник G09](<https://dspace.mit.edu/entities/publication/0a3d3098-028d-4b8b-a280-b80c19b1a345>) · MIT, Abstract, description grammar · Описание задания сопоставляется с возникающим решением.
- Решение для опыта · При смене отделки сравнивать заданные свойства повторно.
- Карточки · [G13](<https://discovery.ucl.ac.uk/id/eprint/10051005/>) (Аннотация)
- Связанные работы · [G09](<https://dspace.mit.edu/entities/publication/0a3d3098-028d-4b8b-a280-b80c19b1a345>) (Аннотация) · Методы · [E073.1](<https://pagesperso.ls2n.fr/~jermann-c/dw/_telech.php?pdf=jh-sac08gcr.pdf#page=1>) (Фрагмент)
- Повторно использовать · — · Сравнить · 75 76

### 78 · Высота окна по ширине и комнате

- **частично** · [rooms](../../tools/hybrid/fresh/synth/rooms.mjs) · [sill, head, formats](../../tests/synthetic-rooms.test.mjs) · [Опыт D68](d68.md) · Явные отметки без прогноза по ширине.
- Условие · Ведомость, назначение помещения, независимый каталог и заданный заранее запасной прогноз
- Маршрут «метод» · Проверить прогноз на других бюро, включая равную ширину при разных высотах.
- Основание вопроса · [rooms.md](../ijs/rooms.md#L91) · [San Diego, Plan G, лист плана](https://www.sandiegocounty.gov/content/dam/sdc/pds/bldg/adu_info/PlanG_36x24.pdf#page=4)
- Чертёж · [Источник PlanG](<https://www.sandiegocounty.gov/content/dam/sdc/pds/bldg/adu_info/PlanG_36x24.pdf#page=4>) · Лист A1, план и Window Schedule · В спальне №2 встречаются марки A и B разной ширины.
- Решение для опыта · Единичный пример не обучает прогноз по ширине.
- Карточки · —
- Связанные работы · — · Методы · [A002.1](<https://pure.kaist.ac.kr/en/publications/form-style-and-function-a-constraint-based-generative-system-for-/>) (Аннотация)
- Повторно использовать · 05 · Сравнить · 02 05 79 80

### 79 · Высоты окон одной комнаты на разных сторонах

- **измерение** · [rooms](../../tools/hybrid/fresh/synth/rooms.mjs) · [primary, crossWall, crossWallSpan](../../tests/synthetic-rooms.test.mjs) · [Опыт D68](d68.md) · По ID помещения, угловой блок из двух рам не распознаётся.
- Условие · Одна комната с окнами на двух сторонах. До прогноза главную рамку выбирать без высоты
- Маршрут «чертежи» · Сопоставить окна одной комнаты на разных стенах, учитывать угловые блоки.
- Основание вопроса · [rooms.md](../ijs/rooms.md#L92) · [San Diego, Plan G, лист плана](https://www.sandiegocounty.gov/content/dam/sdc/pds/bldg/adu_info/PlanG_36x24.pdf#page=4)
- Чертёж · [Источник PlanG](<https://www.sandiegocounty.gov/content/dam/sdc/pds/bldg/adu_info/PlanG_36x24.pdf#page=4>) · Лист A1, спальни 2–4, марки A и B · В одной спальне высота A составляет 4 фута, B на боковой стене — 2 фута.
- Решение для опыта · Сравнивать по идентификатору комнаты, не уравнивать высоты автоматически.
- Карточки · —
- Связанные работы · — · Методы · —
- Повторно использовать · 24 · Сравнить · 24 28 61 78 80

### 80 · Зона деятельности или открытая комната

- **частично** · [activity](../../tools/hybrid/fresh/synth/activity.mjs) · [items, tolerance, samples, rooms, windows](../../tests/synthetic-activity.test.mjs) · [Опыт D94](d94.md) · Сравнение двух привязок и общей метки комнаты. Нет независимой разметки людьми.
- Условие · Открытые зоны, две независимые привязки окон, сохранены неопределённые метки
- Маршрут «чертежи» · Проверить границы кухни и гостиной по оборудованию и плану.
- Основание вопроса · [rooms.md](../ijs/rooms.md#L93)
- Карточка вопроса · [Источник RM04](<https://www.jstage.jst.go.jp/article/aija/76/661/76_661_711/_article/-char/ja/>) · Abstract, open bedrooms · Открытая спальня рассматривается через непрерывность пространства.
- Решение для опыта · Привязка по оборудованию остаётся альтернативой разметке.
- Карточки · [RM04](<https://www.jstage.jst.go.jp/article/aija/76/661/76_661_711/_article/-char/ja/>) (Аннотация), [RM08](<https://www.irbnet.de/daten/iconda/CIB8081.pdf>) (Разделы текста)
- Связанные работы · — · Методы · —
- Повторно использовать · — · Сравнить · 78 79 83

### 81 · Комнаты относительно улицы и входа

- **измерение** · [streetRooms](../../tools/hybrid/fresh/synth/streetRooms.mjs) · [plot.streets, rooms.id, entryWindows, corner](../../tests/synthetic-streetRooms.test.mjs) · [Опыт D92](d92.md) · Участок с двумя явными улицами и именованными комнатами по отрезкам наружных стен.
- Условие · Улица известна независимо от входа. Для различения нужны несовпадающие стороны
- Маршрут «участок» · Нужен участок с независимой уличной границей и экспликация.
- Основание вопроса · [rooms.md](../ijs/rooms.md#L94)
- Карточка вопроса · [Источник RM01](<https://www.energy.gov/sites/prod/files/2013/11/f5/residential_windows_coverings.pdf#page=27>) · PDF с. 27, табл. 8 · Ведомость учитывает сторону дома и тип комнаты.
- Решение для опыта · Переднюю сторону не подменять независимо заданной улицей.
- Карточки · [RM01](<https://www.energy.gov/sites/prod/files/2013/11/f5/residential_windows_coverings.pdf>) (Разделы текста)
- Связанные работы · — · Методы · —
- Повторно использовать · 09 · Сравнить · 09 21 26

### 82 · Этаж, комната и соседняя стена

- **измерение** · [neighbours](../../tools/hybrid/fresh/synth/neighbours.mjs) · [plot.bounds, neighbours, windows, daylight](../../tests/synthetic-neighbours.test.mjs) · [Опыт D88](d88.md) · Просвет по нормали, свет в точках по этажам и комнатам, без отражений и вывода о комфорте.
- Условие · Нужны разные уровни, расстояния до соседей и сравнимые ориентации
- Маршрут «участок» · Сопоставить этаж и просвет до соседнего здания в одинаковых комнатах.
- Основание вопроса · [rooms.md](../ijs/rooms.md#L95)
- Дополнительный контекст · [Источник RM03](<https://www.jstage.jst.go.jp/article/aija/84/758/84_809/_article/-char/en>) · Abstract, illuminance near the window · На узких участках различаются условия у окна и в центре зимой.
- Решение для опыта · Проверять точки и этажи парами с соседом и без него.
- Карточки · [RM02](<https://www.jstage.jst.go.jp/article/aije/88/805/88_174/_article/-char/en>) (Аннотация)
- Связанные работы · [RM03](<https://www.jstage.jst.go.jp/article/aija/84/758/84_809/_article/-char/en>) (Разделы текста) · Методы · —
- Повторно использовать · 54 · Сравнить · 07 54

### 83 · Свет в зонах кухни-гостиной

- **измерение** · [daylight](../../tools/hybrid/fresh/synth/daylight.mjs) · [daylight.points, sky, lightGoal.minimum](../../tests/synthetic-daylight.test.mjs) · [Опыт D86](d86.md) · Прямой вклад неба в точках по явному плану, без солнца и отражений.
- Условие · Разные расчётные точки зон и центра комнаты при одинаковых условиях
- Маршрут «среда» · Считать освещённость отдельно для каждой рабочей зоны общей комнаты.
- Основание вопроса · [rooms.md](../ijs/rooms.md#L96)
- Карточка вопроса · [Источник RM07](<https://www.mdpi.com/1996-1073/12/11/2200>) · Рис. 4 и 6, положение расчётных точек · Для объединённых зон обсуждаются несколько позиций расчёта света.
- Решение для опыта · Не представлять всю комнату одной центральной точкой.
- Карточки · [RM03](<https://www.jstage.jst.go.jp/article/aija/84/758/84_809/_article/-char/en>) (Разделы текста), [RM07](<https://www.mdpi.com/1996-1073/12/11/2200>) (Разделы текста), [S6](<https://venticool.eu/files/venticool_AIVC_v03_TOC.pdf#page=42>) (Работа или статистика)
- Связанные работы · — · Методы · [G036.1](<https://www.sciencedirect.com/science/article/pii/S2096579623000256>) (Аннотация)
- Повторно использовать · 07 80 · Сравнить · 07 55 80

### 84 · Приватность при разных режимах штор

- **частично** · [views](../../tools/hybrid/fresh/synth/views.mjs) · [viewStudy.curtain, open, clear](../../tests/synthetic-views.test.mjs) · [Опыт D81](d81.md) · Геометрия непрозрачной шторы, без разницы освещения и ответов жильцов.
- Условие · Спальня и гостиная, подход, день и вечер, два состояния штор и ответы жильцов
- Маршрут «люди» · Сравнить наблюдаемость при одинаковом окне и разных положениях штор.
- Основание вопроса · [rooms.md](../ijs/rooms.md#L97)
- Карточка вопроса · [Источник RM05](<https://www.jstage.jst.go.jp/article/aije/87/802/87_809/_article/-char/en>) · Abstract, window treatment · Отделены видимость изнутри и оценка видимости снаружи.
- Решение для опыта · Непрозрачная штора в расчёте не задаёт восприятие приватности.
- Карточки · [RM05](<https://www.jstage.jst.go.jp/article/aije/87/802/87_809/_article/-char/en>) (Аннотация)
- Связанные работы · — · Методы · —
- Повторно использовать · 08 10 · Сравнить · 08 48 74

### 85 · Открываемая часть окна

- **измерение** · [operable](../../tools/hybrid/fresh/synth/operable.mjs) · [operable, openableArea, inversions](../../tests/synthetic-operable.test.mjs) · [Опыт D80](d80.md) · Сечение по заданной ведомости, без оценки расхода и частоты пользования.
- Условие · Створки и доступная площадь открывания по комнатам. Для частоты открывания нужен опрос
- Маршрут «чертежи» · Измерять открываемую площадь по ведомости створок.
- Основание вопроса · [rooms.md](../ijs/rooms.md#L98)
- Карточка вопроса · [Источник RM09](<https://www.gov.scot/publications/research-identify-changes-guidance-standard-3-14-ventilation-2015-effective-improving-ventilation-indoor-air-quality/pages/5/>) · Раздел Windows, п. 4.20 · Жителей отдельно спрашивали о пользовании окнами комнат.
- Решение для опыта · Открываемое сечение не доказывает воздухообмен или частоту открывания.
- Карточки · [RM09](<https://www.gov.scot/publications/research-identify-changes-guidance-standard-3-14-ventilation-2015-effective-improving-ventilation-indoor-air-quality/pages/5/>) (Разделы текста), [E7](<https://discovery.ucl.ac.uk/id/eprint/1508661/1/Mavrogianni_Manuscript.pdf#page=1>) (Работа или статистика), [S7](<https://www.sintef.no/en/latest-news/2017/living-with-zero-emission-technology/>) (Описание или архив)
- Связанные работы · [RY06](<https://dergipark.org.tr/en/download/article-file/795930>) (Разделы текста), [W04](<https://doc.ukdataservice.ac.uk/doc/6106/mrdoc/pdf/6106physical_survey_questionnaire.pdf>) (Руководство), [W08](<https://realdania.dk/nyhedsoverblik/nyheder/2023/06/kender-du-typen-altsaa-typehuset>) (Описание дома) · Методы · —
- Повторно использовать · 18 · Сравнить · 07 18 47
