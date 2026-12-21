"""Generate the implementation register from the existing research cards."""

from collections import Counter
from pathlib import Path

from . import library

REPORT = Path("docs/hybrid/evidence.md")
TEST = {
    "decks": "-decks",
    "details": "-details",
    "linework": "-linework",
    "roofview": "-roofview",
    "approach": "-approach",
    "shade": "-shade",
    "veranda": "-veranda",
    "sightlines": "-sightlines",
    "orientation": "-orientation",
    "operable": "-operable",
    "views": "-views",
    "screens": "-screens",
    "boundaries": "-boundaries",
    "spacing": "-spacing",
    "casing": "-casing",
    "daylight": "-daylight",
    "recesses": "-recesses",
    "neighbours": "-neighbours",
    "wing-links": "-wing-links",
    "pediment": "-pediment",
    "projection": "-projection",
    "streetRooms": "-streetRooms",
    "balance": "-balance",
    "activity": "-activity",
    "restyle": "-restyle",
    "proportions": "-proportions",
    "finishes": "-finishes",
    "wings": "-wings",
    "rooms": "-rooms",
    "core": "",
    "openings": "-openings",
    "composition": "-composition",
    "audit": "",
}


def check_links(criteria, routes):
    expected = [f"{i:02}" for i in range(1, 86)]
    for table in (criteria, routes):
        if [r["id"] for r in table] != expected:
            raise ValueError("Нарушена нумерация 01–85")
    for a, b in zip(criteria, routes, strict=True):
        if a["question"] != b["question"]:
            raise ValueError(a["id"])
        for field in ("compare", "reuse"):
            if set(a[field].split()) - set(expected) - {"—"}:
                raise ValueError(a[field])


def validate_status(entry):
    active = entry["state"] in {"частично", "измерение"}
    if not active and entry["state"] not in {"пробел", "нужны данные"}:
        raise ValueError(entry)
    if entry["module"] not in (TEST if active else {"-"}):
        raise ValueError(entry)


def build():
    criteria = library.table(library.IJS / "criteria.tsv")
    routes = library.table(library.IJS / "routes.tsv")
    check_links(criteria, routes)
    registry = library.table(REPORT.with_name("evidence-status.tsv"))
    cards = {c["id"]: c for c in library.cards()}
    rows = []
    for a, b, entry in zip(criteria, routes, registry, strict=True):
        validate_status(entry)
        code = a["id"]
        if code != entry["id"]:
            raise ValueError(code)
        studies = [cards[k] for k in cards[code].get("studies", [])]
        extra = [cards[k] for k in entry["related"].split() if k != "-"]
        rows.append({**a, **b, **entry, "studies": studies, "extra": extra})
    return rows


def refs(cards):
    return (
        ", ".join(
            f"[{s['id']}](<{s['links'][0][1]}>) ({s['status']})" if s["links"] else s["id"]
            for s in cards
        )
        or "—"
    )


def implementation(r):
    key = r["module"]
    if key == "-":
        return "—"
    suite = f"../../tests/synthetic{TEST[key]}.test.mjs"
    src = f"../../tools/hybrid/fresh/synth/{key}.mjs"
    for path in (src, suite):
        if not (REPORT.parent / path).is_file():
            raise ValueError(path)
    return f"[{key}]({src}) · [{r['param']}]({suite})"


def card(r):
    methods = refs(s for s in r["extra"] if s["section"] == 1)
    context = refs(s for s in r["extra"] if s["section"] == 0 and s not in r["studies"])
    return [
        f"### {r['id']} · {r['question']}",
        "",
        f"- **{r['state']}** · {implementation(r)} · {r['limit']}.",
        f"- Условие · {r['condition']}",
        f"- Маршрут «{r['route']}» · {r['next_measure']}",
        f"- Карточки · {refs(r['studies'])}",
        f"- Дополнительный контекст · {context} · Методы · {methods}",
        f"- Повторно использовать · {r['reuse']} · Сравнить · {r['compare']}",
        "",
    ]


def render(rows):
    counts = Counter(r["state"] for r in rows)
    out = [
        "# GenFacade 2.0 · применимость 85 вопросов",
        "",
        " · ".join(f"{key} — {n}" for key, n in counts.items()),
        "",
        "Измерение означает расчёт на синтетической геометрии. Частично — доступен только "
        "указанный признак или параметр. Пробел требует разработки, данные — наблюдений.",
        "Ссылки на параметры ведут к тестам модуля. Тесты не доказывают научные выводы.",
        "Связи карточек взяты из библиотеки. Дополнительный контекст и методы подобраны вручную "
        "для проверки аналогий. Прочтение всех первоисточников не заявлено.",
        "Единицы счёта — вопросы. Связанные работы могут опираться на общие выборки.",
        "",
        "[Вопросы](../ijs/criteria.tsv) · [Протоколы](../ijs/routes.tsv) · "
        "[Связи с кодом](evidence-status.tsv) · "
        + " · ".join(f"[D{i}](d{i}.md)" for i in range(66, 97)),
        "",
        "Пересборка · `python -m tools.hybrid.fresh.evidence`.",
        "",
    ]
    for row in rows:
        out.extend(card(row))
    return "\n".join(out)


if __name__ == "__main__":
    REPORT.write_text(render(build()))
