### Вердикт по `concepts.py`, `volume.py` и `audit.jsonl` (20Vision)

Код [concepts.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/concepts.py) и [volume.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/volume.py) чист, безопасен (чтение из `tarfile` в памяти, проверка SHA-256 и `INSUNITS`), старые данные не затронуты. В [audit.jsonl](file:///root/dev/gen-facade-hybrid/tmp/hybrid/fresh/audit.jsonl) пройдены все 503 проекта (`residential`: 502, `commercial`: 1; 7812 окон, 1 флаг `overlap_x`, 0 ошибок DXF). Главные замечания ниже.

---

### Critical

1. **Что на самом деле подтверждает (и НЕ подтверждает) сверка с DXF**
   - Все 7812 окон совпали с `A-GLAZ` с максимальной ошибкой **`1,28 × 10⁻⁶ м` (1,3 микрона)** — это доказывает, что `plan-level*.dxf` является **машинным экспортом из того же `building.json`**, а не независимым чертежом.
   - **DXF подтверждает только:** целостность экспорта 2D-плана, корректный пересчёт `INSUNITS` (`in/ft/m`) и горизонтальную проекцию `(x, y)` окон.
   - **DXF НЕ подтверждает:** вертикаль (`sill`, `height`, `wall_height`, `floor_to_floor` — в `concepts.tar.gz` вообще нет фасадов/разрезов/крыш), реалистичность (это процедурные AI-концепции с полями `score`/`variant` и шаблонными `sill/height`), а также права на обучение (в [new-data.md](file:///root/dev/gen-facade-hybrid/docs/hybrid/new-data.md#L36) верно указано: *study and research*, без обучения).

---

### Major

1. **Односторонняя сверка `A-GLAZ` в [concepts.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/concepts.py#L44-L48):** проверяется только «нашлась ли линия для окна из JSON», но не проверяются (а) лишние линии `A-GLAZ` в DXF, отсутствующие в JSON, и (б) взаимно-однозначное соответствие `1-to-1` (два окна могут сматчиться на один отрезок).
2. **Фильтр `eligible()` в [volume.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/volume.py#L72-L75) пропускает многоквартирные/блокированные типы:** `kind == 'residential'` включает минимум 12 дуплексов, таунхаусов и гараж-квартир (`2-bedroom-duplex-plans`, `3-bedroom-townhouse-plans`, `modern-townhouse-plans` и др.), что расходится с требованием отделить одноквартирные дома в [new-data.md](file:///root/dev/gen-facade-hybrid/docs/hybrid/new-data.md#L36).
3. **Ограничения 3D-сборки в [volume.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/fresh/volume.py#L29-L55):**
   - Строятся только ортогональные стены (не переносится на реальные IFC с эркерами/скошенными гранями вроде `Hulstveld`).
   - Нет перекрытий (`floor_to_floor - wall_height` остаётся щелью между этажами), нет крыши, не проверяются угловые нахлёсты стен толщиной `t` и **внешняя нормаль** (ориентация фасада наружу).

---

### Какие признаки нужны для готового 3D-эталона

Каждый признак должен иметь метку **происхождения (`provenance`)**: `ifc_3d` / `measured_elevation` / `derived_from_plan` / `unknown` (чтобы никогда не путать независимый фасад с достроенным из JSON).

1. **Паспорт и права:** `house_id`, `family_id`, `source_id`, `stratum` (`bim_demo` / `arch_drawings` / `as_built` / `ai_concept`), `building_type` (`single_family` / `duplex` / `townhouse` / `unknown`), `license`, `sha256`.
2. **Уровни:** отметки всех уровней (`z_floor`), `wall_height`, `floor_to_floor`, `z_grade` (цоколь/земля) и явный флаг **жилой vs вспомогательный/кровельный уровень** (урок `Field-Viewer`).
3. **Оболочка стен:** ось `(x1, y1, x2, y2)` (не мировой AABB!), толщина `t`, **внешняя нормаль** (задаёт локальный `X` слева направо снаружи), признак `exterior`, принадлежность крылу и **2D-силуэт стены** (включая фронтоны и вырезы).
4. **Крыша и перекрытия:** контуры перекрытий, тип крыши, отметки карниза/конька и свесы — без них невозможно проверять фронтонные/мансардные окна и локальные ограничения высоты.
5. **Проёмы и контекст:** раздельные классы (`window`, `door`, `french_door`, `transom`, `sidelight`, `bay_window`, `roof_window`), `wall_id`, `level`, `(x, width, sill_z, height)`, источник вертикали, `rooms` (с явным `unknown`), роль входа и выход наружу (`street`/`terrace`/`yard`/`unknown`).
6. **Слои и проверки целостности:** `forbidden`-зоны отдельно от дверей, контур обрамления/отделки отдельно от проёма, проверка `1-to-1` с исходником, проверка 3D-коллизий и журнал противоречий без автоисправления.
