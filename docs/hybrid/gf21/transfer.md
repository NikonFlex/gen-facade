# gf#825 · Что дают жилые проекты для проверки оформления

[проверено] 21.12.2026 UTC · [Замеры TSV](transfer.tsv) · [D98](../d98.md) · [D99](../d99.md)

В одной гостиной Бёрли два окна различаются по высоте на 225 мм. В одной спальне Салинаса разница составляет 24 дюйма, хотя верх совпадает. Для оформления важны отдельные границы каждого окна. Выравнивание подоконников по комнате изменило бы проект. Оба случая допускают общую комнату и разные стороны, но одновременно меняется ширина. Они не доказывают, что высоту можно восстановить по ширине и комнате.

Проверены два разных проектировщика по штампам, Design Path Studio и Avon Project Services, плюс контрольный Plan G из D98. В Бёрли есть конкретный участок и проект пары домов. В США это типовые решения. Ни для одного комплекта не установлено соответствие построенному объекту. Чертежи сверены визуально, числа сняты с подписей, без обмера пикселей. Страницы PDF считаются с единицы.

## Вопрос 29 · Что делим

[проверено] D1, [Preference for void-to-solid ratio in residential facades](https://www.sciencedirect.com/science/article/abs/pii/S0272494412000126), Introduction, первый абзац. В доступном через веб-поиск фрагменте издателя названы окна, двери и арки, знаменатель — площадь глухой стены. Прямой запрос страницы вернул 403. Полный текст и цитируемая там книга не проверены.

Для расчёта здесь T — прямоугольная полоса наружной стены от чистого пола до Top of Plate, O — площадь объединения номинальных прямоугольников наружных окон и дверей внутри полосы. Фронтон, цоколь, обрамления и инженерные элементы исключены. Это явно ограниченная версия показателя. На рассмотренных полосах проёмы не перекрываются, поэтому площади сложены. Доля от всей полосы равна O/T, отношение к глухой части равно O/(T−O), при T=O оно не определено. Ни одно число не измеряет чистое стекло.

### G · County of San Diego, Single Family Dwelling Plan G

[проверено] PDS 676, Rev. 01/01/2026. [План A1 и обе ведомости, с. 4](https://www.sandiegocounty.gov/content/dam/sdc/pds/bldg/adu_info/PlanG_36x24.pdf#page=4), [A3, с. 6](https://www.sandiegocounty.gov/content/dam/sdc/pds/bldg/adu_info/PlanG_36x24.pdf#page=6), [A4, с. 7](https://www.sandiegocounty.gov/content/dam/sdc/pds/bldg/adu_info/PlanG_36x24.pdf#page=7). На фасадах слева направо по взгляду снаружи

- Front — A, F, дверь 1, F, A, C, A.
- Back — C, D, E, дверь 4, A.
- Left — B, C, B. Right — B, C.

В ведомости четыре G-A, три G-B, четыре G-C, по одному G-D и G-E, два G-F. Наружные двери — G-1 и G-4. Две вставки F стоят рядом с дверью, их общая с ней ширина 2 + 3 + 2 = 7 футов совпадает с цепочкой на плане. Внутренние двери исключены. В квадратных футах

- T = 2 × (54 + 32) × 8 = 1376.
- O = 4×5×4 + 3×4×2 + 4×3×2 + 8×4 + 3×3 + (2×2 + 3 + 6)×(6 + 8/12) = 255⅔.
- O/T = **18,58%**, O/(T−O) = **0,22821**. Если удалить только двери 1 и 4, теряются 60 фут² и доля падает до 14,22% с сохранением F. На Right отдельно O/T = (4×2 + 3×2)/(32×8) = 5,47%.

[проверено] Вопросы 78–79. В спальне №2 от переднего правого угла до начала каждого из двух окон отложено 4 фута. По Front центр A в 4 + 5/2 = 6,5 фута от угла, по Right центр B в 4 + 4/2 = 6 футах. Высоты 4 и 2 фута. На A3 верх B в 6′8″, низ по расчёту в 4′8″. Отдельную численную отметку A в спальне №2 не переношу с другого окна. Спальни №3 и №4 тоже имеют пару A/B, это повтор внутри проекта.

### S · Design Path Studio, City of Salinas, ADU 2A Craftsman

[проверено] Дата штампа 02-08-2023. [A0.1, с. 8](https://www.salinas.gov/files/sharedassets/city/v/1/community-development/housing-documents/plan-set-2a-for-public-distribution.pdf#page=8), [A1.1, с. 9](https://www.salinas.gov/files/sharedassets/city/v/1/community-development/housing-documents/plan-set-2a-for-public-distribution.pdf#page=9), [A3.1, с. 14](https://www.salinas.gov/files/sharedassets/city/v/1/community-development/housing-documents/plan-set-2a-for-public-distribution.pdf#page=14). Буквы видов и марки окон образуют разные списки.

- Вид C вдоль верхнего края плана. Два S-C в ванных и S-E кухни имеют одну ширину 30″ при высотах 18″ и 36″. Размерная цепочка в дюймах слева направо **на плане** даёт 45 + 30 + 136 + 30 + 139 + 30 + 41 = 451 (37′7″). Центры 60, 226 и 395″, на виде с обратным направлением оси — 56, 225 и 391″ от левого края вида. T = 451×96 = 43 296 дюйм². O = 2×30×18 + 30×36 = 2160 дюйм². O/T = **4,99%**, O/(T−O) = **0,05251**. EL6 исключён из окон и дверей.
- Вопросы 78–79. Правая на плане спальня выходит на виды A и D. Два S-A по 30×24″ разделены 12″, S-D имеет 72×48″. Суммарная ширина группы с простенком тоже 72″. Слияние группы уничтожит простенок. Верх везде 80″, низ 56″ и 32″. От правого переднего угла спальни центры A в 41 + 15 = 56″ и 98″, D в 30 + 36 = 66″ по другой стене.
- Левая спальня имеет два S-A и один S-B на виде B. У S-B ведомость называет гостиную, хотя из четырёх B три выходят из гостиной и одно из спальни. Для связи с комнатой использован план. По краям дома на видах B и D также есть по S-G.
- У S-F в ведомости верх 6′8″, на A1.1 стоит ABOVE, на виде A окно показано во фронтоне над тремя B. Число экземпляров взято с вида. Вертикальная координата спорная, в TSV оставлена NA. Общую долю по всем стенам S не вывожу.

### P · Avon Project Services, Burley, два сблокированных дома

[проверено] Land adjacent to Council Car Park, As Proposed, June 2019, Rev A. [P574/201, с. 1, планы и Window Schedule](https://www.newforestnpa.gov.uk/wp-content/uploads/2026/03/P574-201-Rev-A-Proposed.pdf#page=1), [P574/201/2, с. 2, Front, Rear и Side Elevation A](https://www.newforestnpa.gov.uk/wp-content/uploads/2026/03/P574-201-Rev-A-Proposed.pdf#page=2). Только дом 1, слева на плане и справа на Rear. Указаны размеры строительных проёмов в мм без каменных подоконников и верхних элементов. На видах связь по этажу и порядку, без повторения марок.

- Вопрос 79. На Ground Floor в Lounge переднее P-W1 имеет 1022×1275 мм, боковое P-W2 ближе к передней стене имеет 685×1050 мм. Второе боковое W2 относится к WC. На Side A им соответствуют два нижних окна, у WC есть OG. Координату верха по этим видам не назначаю.
- Вопрос 78. На Rear кухонное P-W3 (1022×1050) и окна Bed 1 типа W1 (1022×1275) относятся к разным этажам. Одинаковая ширина допускает разные высоты. Разница площади одного проёма 1022×225 = 229 950 мм². Меняются этаж и функция. На плане верхнего этажа у Bed 1 два окна на одной стороне, это не пара для вопроса 79.
- Сверка количества в доме 1. Внизу W1, два W2 и W3, наверху четыре W1 и P-W4 ванной. Итого девять окон, на видах Front 3, Rear 3, Side A 3. Размерные цепочки дают 1023 вместо 1022 у W1 и W3, 798 вместо 797 у W4. Для площадей использована ведомость. Причина расхождения в 1 мм неизвестна. Точность привязки до миллиметра по этой паре листов не подтверждена.

## D99 · Где заканчивается проверка

[проверено] На 1bbaee68, Node v22.23.3 повтор дал побайтовое совпадение с [таблицей](../d99-capacity.tsv). В [cases и experiment](../../../tools/hybrid/fresh/synth/capacity.mjs) 10 семейств × 8 обычных условий × 4 профиля × 25 seed. Принято 7800/8000. Два полных отказа wings по 100 попыток приходятся на terrace и up. Отдельно отклонены 2000/2000 контролей. В 7800/7800 успешных повторах fixed получены те же стены и площадь стекла с seed 77 при передаче собственных проёмов и ролей. В сценарии room задан один интервал стены 0 для гостиной. Пары сторон реальной комнаты здесь не проверялись.

[Функция ratios](../../../tools/hybrid/fresh/synth/openings.mjs) различает openRatio и openToSolid. В выгрузке D99 есть windowRatio и glassRatio, нет openToSolid. Из диапазонов этих двух столбцов нельзя восстановить вопрос 29. Полосы G и S также нельзя сравнивать как две оценки одной совокупности домов.

```sh
node --v8-pool-size=1 tools/hybrid/fresh/synth/capacity-audit.mjs | diff -q docs/hybrid/d99-capacity.tsv -
```

[не проверено] Перенос оформления на эти проекты отложен. Для будущей сверки нужны исходные идентификаторы комнаты, стены, этажа и экземпляра, направление оси, единицы, координаты и различение размера окна и строительного проёма. Проверяемые ошибки уже видны в примерах — потеря простенка S, замена двух высот одной в G или P, перенос отметки на фронтон S. Нет запуска оформления на чертежах, замера отклонений результата или основания назначать универсальные размеры.

## Повтор и права

[проверено] В TSV строка объединяет экземпляры одной марки в пределах указанного проекта и варианта. Для P только дом 1. count — количество, width и height — по ведомости, head — верх от пола, bottom = head − height, area_each = width × height в квадрате указанной единицы. NA означает отсутствие принятого значения или неприменимость. 1 фут = 12 дюймов, 1 дюйм = 25,4 мм. Для G сумма count × area_each по всем строкам G равна 36 816 дюйм². Для S считать только S-C и S-E на виде C. Хеши исходных PDF по SHA-256

```text
G 471f3d533688ac2bd9a196053ca6572de26967c98d4be41cb5609b957f565323
S c1d86269670e6608c7e7befe3302bf1ba5eddabddd3ca2a29e5eb9937bd417a9
P 76c9c5567eff0d09fad5a8fc57ecf1dfebacb3bf3699844465333c8c7bb6bc76
```

[проверено] На G с. 4 есть оговорка County об ответственности. У S с. 8 правая колонка ограничивает использование исходным проектом и указывает copyright, на листах есть пометка о применении в Salinas. У P с. 1 справа вверху APS Ltd. требует письменного согласия на копирование или повторное использование. Открытая лицензия на чертежи не установлена. Здесь только ссылки, фактические параметры и собственные расчёты. Код, изображения и ресурсы из комплектов не заимствованы.

[проверено] Поиск и отрицательные результаты 21.12.2026

- `filetype:pdf "window schedule" "ADU" "pre-approved" elevations bedroom architect site:gov` и `"window schedule" "ADU" architect filetype:pdf "elevations" site:gov -salinas -sandiegocounty "bedroom" preapproved`. [Riverside, с. 8](https://riversideca.gov/cedd/sites/riversideca.gov.cedd/files/adu/3%20Bedroom%201200%20sf%20-%20WEB.pdf#page=8) и [Moreno Valley, с. 2](https://moval.gov/adu/pdf/plans/1-bedroom-Plan3-SitePlan-T24.pdf#page=2) также подписаны Design Path Studio. Независимость по городу была бы ложной. [Upland](https://www.uplandca.gov/Documents/Development%20Services/Building%20and%20Safety/Pre-Approved%20ADU%20Plans/484R%202_Clean.pdf?t=202603301108060) вернул HTTP 403.
- `filetype:pdf "window schedule" "ground floor plan" "dwelling" "elevations" site:nsw.gov.au architect proposed residence`. [NSW Planning Portal](https://apps.planningportal.nsw.gov.au/prweb/PRRestService/DocMgmt/v1/PublicDocuments/DATA-WORKATTACH-FILE%20PEC-DPE-EP-WORK%20PAN-570521%2120250908T065914.523%20GMT) — одна страница Site Plan, в индексе есть лист 7, самой ведомости в этом PDF нет.
- `filetype:pdf "window schedule" "floor plan" "elevations" architect house "bedroom" site:gov.uk proposed house windows schedule` дал P. Для повторной сверки D98 использованы `site:sandiegocounty.gov Plan G ADU architect 36x24 plans county san diego` и `"void-to-solid ratio" "arches" facade openings doors S0272494412000126`.

### Проверка таблицы из корня проекта

```sh
python3 - <<'PY'
import csv,pathlib
p=pathlib.Path("docs/hybrid/gf21/transfer")
def check(rows,md):
 by={r['id']:r for r in rows}
 assert len(rows)==len(by)
 assert set(by)==set("D1 D99 G-A G-B G-C G-D G-E G-F G-1 G-4 S-A S-B S-C S-D S-E S-F S-G P-W1 P-W2 P-W3 P-W4".split())
 for k,r in by.items():
  assert f"]({r['source']}" in md and r['source'] and k in md and all(r.values())
  if '-' not in k: continue
  w,h,a,n=[int(r[x]) for x in ('width','height','area_each','count')]
  assert w*h==a and min(w,h,n)>0
  if r['head']!='NA': assert int(r['head'])==h+int(r['bottom'])
 def area(keys):
  return sum(int(by[k]['count'])*int(by[k]['area_each']) for k in keys.split())
 assert area("G-A G-B G-C G-D G-E G-F G-1 G-4")==36816
 assert area("S-C S-E")==2160
 assert sum(int(by[k]['count']) for k in by if k.startswith('P-'))==9
rows=list(csv.DictReader(p.with_suffix('.tsv').open(),delimiter='\t'))
md=p.with_suffix('.md').read_text().split('### Проверка таблицы')[0]
check(rows,md)
for bad in (rows[:-1],rows+rows[:1],[dict(rows[0],source='broken')]+rows[1:],rows[:-1]+[dict(rows[-1],width=1)]):
 try: check(bad,md)
 except AssertionError: continue
 raise RuntimeError
for keys,t in [(("G-A G-B G-C G-D G-E G-F G-1 G-4"),172*8*144),("S-C S-E",451*96)]:
 o=sum(int(r['area_each'])*int(r['count']) for r in rows if r['id'] in keys.split())
 print(keys, o, t, f"{o/t:.2%}", f"{o/(t-o):.5f}")
PY
```
