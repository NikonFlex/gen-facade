<a id="src-что-подтверждает-литература-для-24-профилей-gf-837"></a>

# Что подтверждает литература для 24 профилей · gf#837

[Проверено] [Таблица по ID](style-literature.tsv) сопоставляет основные записи [profiles21](https://github.com/NikonFlex/gen-facade/blob/017035208482ac937755172219b8610e345d2a58/tools/hybrid/fresh/synth/styles21.mjs) с публикациями. Номера деталей взяты из [справочника](https://github.com/NikonFlex/gen-facade/blob/017035208482ac937755172219b8610e345d2a58/docs/hybrid/gf21/inventory-map.tsv). Варианты не объединены с основными записями. Источники и пределы проверки приведены ниже.

**Ни один комплект целиком не подтверждён как характерный для направления.** В строках 9, 10, 11, 13, 15, 16 и 17 нашлось прямое описание хотя бы одной выбранной детали. Наиболее содержательная связь у фахверка. Стойки, балки и раскосы образуют систему, причём положение крестов различается даже внутри одного региона. Для английского кирпичного дома совпадение ограничено трубой в одном проекте. По нему нельзя распознать направление.

<a id="src-как-читать-таблицу"></a>

## Как читать таблицу

- В столбце sources буквы отсылают к записям ниже. Ссылки идут в том же порядке. В locator числа без обозначений означают страницы публикации.
- [Проверено] относится к описанию в указанной области. Знак `+` отмечает прямо описанный вид детали хотя бы у одного объекта. Он не подтверждает параметры её отрисовки или совместимость со всеми соседними деталями.
- [Не проверено] Знак `≈` означает частичное соответствие или аналогию. `—` означает отсутствие соответствия выбранным деталям. `?` отмечает пробел в рассмотренных источниках. Все номера в items без прямого подтверждения остаются гипотезами. По редкости нельзя вводить геометрический запрет.
- Для всех ID остаются неизвестными обязательность, частоты сочетаний, допустимая насыщенность и точные параметры стыков. Если указан вид ската, численный угол всё равно неизвестен. Материал несущего каркаса не определяет облицовку. Если для входа, этажности или палитры нет отдельного описания, они также неизвестны.
- W/H обозначает ширину одного проёма, делённую на высоту. WWR показывает долю проёмов в площади стены. Ритм описан через оси, группировку или повторение элементов там, где их называет источник.

<a id="src-что-можно-перенести-и-где-остановиться"></a>

## Что можно перенести и где остановиться

**Окна.** Для ID 23 в работе I пересказана рекомендация Палладио. Если принять высоту за две ширины и ещё шестую часть ширины, то H/W = 13/6 и W/H = 6/13. Это арифметическое прочтение текста. В том же разделе отмечено отсутствие точного общего правила. Ширина зависит от длины комнаты, размер повторяется в пределах этажа, центры совмещаются по вертикали. Ни для обмеров двух вилл из Y, ни для ID 13 и 14 такой коэффициент здесь не установлен. Для ID 16 две ячейки по ширине створки не задают высоту проёма. Для ID 21 и 24 WWR нельзя подставить вместо W/H. В Z описание этажности перед таблицей 2 расходится с самой таблицей, поэтому сохранена только бесспорная привязка модели 1.

**Крыша и вход.** У ID 2 и 4 совпадают детали 30 и 132. В H отличительным решением служит показ конструкции и коммуникаций. В B изучены хозяйственные постройки. Эти источники не подтверждают зенитный фонарь ни в одном из двух профилей. Для ID 18 деталь 75 относится к козырьку над входом. У ID 12 окно и дверь дома выходят на веранду, её наружное остекление требует отдельного свидетельства.

**Границы названий.** ID 5–7 смешивают географию, назначение и материал. Для ID 8 швейцарский дом и польское заимствование разделены. ID 10 и 11 могут пересекаться с классицизмом, а ID 15–18 описывают то материал, то период, то функцию дома. ID 19 и 20 связаны с американским Arts and Crafts, но признак свеса у бунгало не даёт размера свеса Prairie. Для ID 21–24 география не определяет единый тип жилья. Городской особняк Экс-ан-Прованса не представляет сельскую застройку, а фермы Альмерии не заменяют выборку вилл.

<a id="src-проверенные-публикации"></a>

## Проверенные публикации

- **L · ID 1**. [Lin и др. Minimalist Housing as Environmental Intelligence, Buildings, 2026](https://mdpi-res.com/d_attachment/buildings/buildings-16-00890/article_deploy/buildings-16-00890.pdf). DOI 10.3390/buildings16050890. Сравнение четырёх домов, с. 11–12. Открытость Farnsworth и многослойное ограждение House in a Plum Grove показывают разные способы работы со светом.
- **F · ID 1**. [Aguilera-Benito и др. Experimental Analysis of Passive Strategies in Houses with Glass Façades, Sustainability, 2021](https://mdpi-res.com/d_attachment/sustainability/sustainability-13-08652/article_deploy/sustainability-13-08652.pdf). DOI 10.3390/su13158652. Аннотация и с. 3. Для опыта с моделями выбрали Farnsworth с остеклением со всех сторон. Исходный дом прямоугольный, с западным входным крыльцом.
- **H · ID 2**. [H. A. Steiner. Centre Pompidou, Companions to the History of Architecture, Wiley, 2017](https://researchconnect.buffalo.edu/en/publications/centre-pompidou-renzo-piano-and-richard-rogers/). Проверена только аннотация главы, DOI 10.1002/9781118887226.wbcha155. Стальные колонны, фермы и тяги вместе с коммуникациями образуют фасад парижского центра. Жилой выборки нет.
- **D · ID 3**. [Saarinen и др. Individually Designed House in Finland, Buildings, 2022](https://mdpi-res.com/d_attachment/buildings/buildings-12-02246/article_deploy/buildings-12-02246.pdf). DOI 10.3390/buildings12122246. С. 15, 17 и 20. В проекте учитывают южное солнце, северный лес и установку солнечных панелей. Деревянный каркас относится к устройству стены.
- **B · ID 4**. [Komarzyńska-Świeściak и Wancel. Reintegrating Marginalized Rural Heritage, Sustainability, 2025](https://mdpi-res.com/d_attachment/sustainability/sustainability-17-07166/article_deploy/sustainability-17-07166.pdf). DOI 10.3390/su17157166. С. 1, 24 и 27. Шесть комплексов амбаров Краковско-Ченстоховской возвышенности. Большой проём служит для проезда, его заполнение воротами существенно для интерпретации.
- **N · ID 5**. [Oppedal и Kvande. Carbon Footprints of a Conventional Norwegian Detached House Exposed to Flooding, Buildings, 2024](https://mdpi-res.com/d_attachment/buildings/buildings-14-01967/article_deploy/buildings-14-01967.pdf). DOI 10.3390/buildings14071967. С. 3 и § 2.3.2 на с. 9. У расчётного дома Arv есть два окна до земли. Авторы изучают ущерб от наводнения.
- **S · ID 6**. [I. Persson. Advertising Stories of Second Homes in the Swedish Welfare State, Tourism Review International, 2014](https://www.diva-portal.org/smash/get/diva2%3A833947/FULLTEXT01.pdf). Авторская версия, с. 3 PDF, Red Cottages Versus Vacation Houses of Modernity. Красная дача как культурный образ при анализе рекламы. Частоту окраски автор этим не измеряет.
- **K · ID 7**. [Häkkänen, Ilgın и Karjalainen. The Current State of the Finnish Cottage Phenomenon, Buildings, 2022](https://mdpi-res.com/d_attachment/buildings/buildings-12-00260/article_deploy/buildings-12-00260.pdf). DOI 10.3390/buildings12030260. Работа обозначена Review. Использованы подпись к рис. 5b на с. 6 и собственные результаты интервью с поставщиками на с. 14. Выборка смещена в сторону срубов.
- **G · ID 8**. [Alonso de los Ríos. Intervention Projects in the Rural Alpine Environment, Heritage, 2024](https://mdpi-res.com/d_attachment/heritage/heritage-07-00265/article_deploy/heritage-07-00265.pdf). DOI 10.3390/heritage7100265. § 3.2, с. 17. Описание исходного объёма Gugalun в Верзаме. Устройство деревянных углов связано с несущей системой.
- **O · ID 8**. [Górski и др. Świdermajer, Land, 2022](https://mdpi-res.com/d_attachment/land/land-11-00374/article_deploy/land-11-00374.pdf). DOI 10.3390/land11030374. С. 1, 6, 10–11. Свесы и ажурный декор относятся к польской интерпретации швейцарского стиля под Отвоцком.
- **T · ID 9**. [P. K. Arlet. Form and Detail in the Half-Timbered Architecture of Western Pomerania, Arts, 2025](https://mdpi-res.com/d_attachment/arts/arts-14-00018/article_deploy/arts-14-00018.pdf). DOI 10.3390/arts14010018. С. 5–6 и 12. В Неборуве у дома № 34 диагональная решётка во фронтоне, в Летнине кресты по сторонам входа. На с. 12 сопоставлены шаг стоек и заполнение при разных покрытиях.
- **V · ID 10, 14**. [Т. М. Глибкина. Развитие стиля классицизм в деревянной жилой застройке Вологды XIX века, AMIT, 2023](https://marhi.ru/AMIT/2023/2kvart23/PDF/01_glibkina.pdf). С. 30–32, рис. 3–4. Раздельно разобраны рядовые дома и дома с центральным портиком. Для второго типа описаны 5–9 осей, колонны либо пилястры и фронтон.
- **P · ID 11**. [Е. Г. Лапшина, В. Г. Шаронова. Архитектурно-пространственная характеристика главного дома сельских дворянских усадеб Пензенской области, AMIT, 2019](https://marhi.ru/AMIT/2019/1kvart19/PDF/09_lapshina_sharonova.pdf). С. 125–126. Архивы и обследование. В регионе выявлены 42 сохранившиеся усадьбы. Авторы приводят и симметричные, и асимметричные решения.
- **R · ID 12**. [Sultanguzin и др. Using of BIM, BEM and CFD technologies for design and construction of energy-efficient houses, E3S Web of Conferences, 2019](https://www.e3s-conferences.org/articles/e3sconf/pdf/2019/50/e3sconf_ses18_03014.pdf). С. 1–2, DOI 10.1051/e3sconf/201912403014. Проект в контексте российского климата. Навес регулирует сезонное поступление света через окно и стеклянную дверь. Местоположение по адресам авторов не выводим.
- **A · ID 13, 14**. [A. D. F. Hamlin. A Text-Book of the History of Architecture, College Histories of Art](https://www.gutenberg.org/files/26319/26319-h/26319-h.htm). Разделы The Ionic Order, Use of the Orders и гл. XXV The Classic Revivals in Europe, The Eighteenth Century. Различены античная конструкция ордера и позднее воспроизведение портика. Оценочные суждения автора не использованы.
- **M · ID 15, 19**. [C. Myers, ред. History of Modern Art, Arts & Crafts, Art Nouveau, and Toward Expressionism](https://pressbooks.pub/art104/chapter/arts-crafts-art-nouveau-and-toward-expressionism/). Открытый учебник курса ART 104, разделы Craftsmanship and community, A medieval ideal и Design, Interiors, & Architecture. Дом Морриса и Уэбба рассмотрен отдельно от американского бунгало. Это архитектурный раздел курса истории искусства.
- **E · ID 16, 17, 18**. [H. D. Eberlein. The Architecture of Colonial America, 1915](https://www.gutenberg.org/files/59120/59120-h/59120-h.htm). Историческая монография, гл. III, IV и VI. Региональные описания и сравнения домов. Термины Colonial и Georgian трактуются в границах авторской классификации. Книга не даёт современной статистики.
- **W · ID 20**. [Vaughan и Ostwald. Examining the Position of Wright’s Fallingwater in the Context of His Larger Body of Work, Fractal and Fractional, 2022](https://mdpi-res.com/d_attachment/fractalfract/fractalfract-06-00187/article_deploy/fractalfract-06-00187.pdf). DOI 10.3390/fractalfract6040187. С. 2. Характеристика Prairie дана в историческом введении. Расчёт фрактальной размерности в статье не измеряет уклон или ширину окна.
- **J · ID 21**. [Al Tawayha, Braganca и Mateus. Contribution of the Vernacular Architecture to the Sustainability, Sustainability, 2019](https://mdpi-res.com/d_attachment/sustainability/sustainability-11-00896/article_deploy/sustainability-11-00896.pdf). DOI 10.3390/su11030896. § 4.1 и 4.3, рис. 7 и 10–13. Сопоставлены старая и новая части Наблуса. Учитываются ориентация проёмов и приватность.
- **X · ID 22**. [I. Castaldo. Le quartier Mazarin, Presses universitaires de Provence](https://books.openedition.org/pup/pdf/12802). Глава L’œuvre de Pierre Pavillon, с. 81–82. Фасад особняка Maurel de Pontevès и сравнение карниза с ратушей. Атрибуция архитектору обсуждается автором.
- **I · ID 23**. [E. C. Giovannini. Making Palladio Digitally Explicit, Nexus Network Journal, 2023](https://link.springer.com/article/10.1007/s00004-023-00658-8). Раздел Chapters XXV–XXVI on the Dimensions of Doors and Windows and Their Ornaments. Автор разбирает предписания трактата, отдельно для дверей и окон.
- **Y · ID 23**. [Dawes, Ostwald и Lee. The Mathematics of ‘Natural Beauty’ in the Architecture of Andrea Palladio and Le Corbusier, Fractal and Fractional, 2023](https://mdpi-res.com/d_attachment/fractalfract/fractalfract-07-00139/article_deploy/fractalfract-07-00139.pdf). DOI 10.3390/fractalfract7020139. С. 1–3, рис. 1. Для Палладио выбраны Malcontenta и Rotonda. Описание симметрии не позволяет переносить модуль сетки плана на шаг проёмов.
- **Z · ID 24**. [Sáez-Pérez, García Ruiz и Tajani. Assessment of the Thermal Properties of Buildings in Eastern Almería, Sustainability, 2024](https://mdpi-res.com/d_attachment/sustainability/sustainability-16-00746/article_deploy/sustainability-16-00746.pdf). DOI 10.3390/su16020746. § 3.1, с. 4–5, табл. 1–3. Из 27 сельских домов составлены три расчётные модели. Значения для модели зависят от стороны света.

<a id="src-проверка-и-воспроизводимость"></a>

## Проверка и воспроизводимость

[Проверено] В таблице 24 строки данных. При сверке проверяются порядок, ID, точные названия и списки items из profiles21, заполнение 14 полей и наличие каждого URL в этой библиографии. Повторить из корня репозитория можно командой ниже.

```sh
node --input-type=module <<'JS'
import {profiles21} from './tools/hybrid/fresh/synth/styles21.mjs'
import fs from 'node:fs'
import assert from 'node:assert/strict'
const [h,...rows]=fs.readFileSync('docs/hybrid/gf21/style-literature.tsv','utf8').trim().split('\n').map(l=>l.split('\t'))
assert.equal(rows.length,24)
const md=fs.readFileSync('docs/hybrid/gf21/style-literature.md','utf8')
const refs = new Map([...md.matchAll(/^- \*\*(\w) · ID .*?\]\((https?:\/\/[^)]+)\)/gm)].map(([,k,u])=>[k,u]))
assert.equal(refs.size,23)
for(const [i,r] of rows.entries()){
const p=profiles21[i]
assert.equal(r.length,h.length)
assert(r.every(x=>x.trim()))
assert.deepEqual(r.slice(0,3),[String(p.id),p.label,p.items.join(',')])
assert.equal(r.length,14)
assert.deepEqual(r[5].split(' '),Array.from(r[3],k=>refs.get(k)))
for (const u of r[5].split(' ')) assert.equal(new URL(u).protocol,'https:')
const mentioned = (r[12]+' '+r[13]).match(/\d+/g) ?? []
for(const item of p.items) assert(mentioned.includes(String(item)))
}
console.log('OK',rows.length,h)
JS
```

[Проверено] В 20 случаях получен текст PDF или HTML прямым запросом. Для H, M и R прямой запрос вернул HTTP 403. В веб-инструменте прочитаны аннотация H в репозитории университета Буффало, глава M и страницы статьи R. Ссылки ведут на прочитанные материалы. DOI приведены как идентификаторы. Доступность из другой сети не гарантирована.

[Не проверено] Поиск не исчерпывает литературу. Особенно слаба связь с конкретными деталями у современных рыночных названий. Примеры запросов для продолжения поиска по пробелам — `"modern barn" architecture Poland gable single family houses`, `"mas provençal" "ouvertures" étude architecture rurale Provence`, `Swedish summer cottage red wooden facade architecture`, `современный индивидуальный жилой дом коттедж архитектура фасад коттеджных поселков Россия`. Проекты из рекламы и сайты продавцов как доказательства не использовались.
