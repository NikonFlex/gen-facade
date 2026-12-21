"""Generate the implementation register from the existing research cards."""

import re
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
    "openings": "-openings",
    "composition": "-composition",
    "shortlist": "-shortlist",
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


PLAN_G = "https://www.sandiegocounty.gov/content/dam/sdc/pds/bldg/adu_info/PlanG_36x24.pdf#page=4"


def primary_source(row, record):
    code = row["id"]
    if code != record["id"] or not all(
        (record.get(k) or "").strip() for k in ("locator", "observation", "transfer")
    ):
        raise ValueError(code)
    links = {s["id"]: s["links"][0][1] for s in row["studies"] + row["extra"] if s["links"]}
    if code in {"78", "79"}:
        links["PlanG"] = PLAN_G
    if record["primary"] not in links:
        raise ValueError(code)
    direct = {s["id"] for s in row["studies"]}
    role = "Карточка вопроса" if record["primary"] in direct else "Дополнительный контекст"
    url = links[record["primary"]]
    if url == PLAN_G:
        role = "Чертёж"
    if page := re.search(r"PDF с\. (\d+)", record["locator"]):
        url = url.partition("#")[0] + "#page=" + page[1]
    return {**record, "primary_url": url, "role": role}


def basis(route):
    name = route["original"]
    if name not in {
        "README.md",
        "field.md",
        "grammars.md",
        "massing.md",
        "perception.md",
        "rhythm.md",
        "rooms.md",
        "terraces.md",
    }:
        raise ValueError(name)
    lines = (library.IJS / name).read_text().splitlines()
    prefix = "| " + route["id"] + " |"
    line = (
        1 if name == "field.md" else next(i for i, t in enumerate(lines, 1) if t.startswith(prefix))
    )
    link = f"[{name}](../ijs/{name}#L{line})"
    if route["id"] in {"78", "79"}:
        link += f" · [San Diego, Plan G, лист плана]({PLAN_G})"
    return link


def build():
    criteria = library.table(library.IJS / "criteria.tsv")
    routes = library.table(library.IJS / "routes.tsv")
    check_links(criteria, routes)
    registry = library.table(REPORT.with_name("evidence-status.tsv"))
    cards = {c["id"]: c for c in library.cards()}
    rows = []
    primary = library.table(REPORT.with_name("d98-primary.tsv"))
    for a, b, entry, record in zip(criteria, routes, registry, primary, strict=True):
        validate_status(entry)
        code = a["id"]
        if code != entry["id"]:
            raise ValueError(code)
        studies = [cards[k] for k in cards[code].get("studies", [])]
        extra = [cards[k] for k in entry["related"].split() if k != "-"]
        row = {**a, **b, **entry, "studies": studies, "extra": extra, "basis": basis(b)}
        rows.append({**row, **primary_source(row, record)})
    return rows


def refs(cards):
    return (
        ", ".join(
            f"[{s['id']}](<{s['links'][0][1]}>) ({s['status']})" if s["links"] else s["id"]
            for s in cards
        )
        or "—"
    )


EXPERIMENTS = dict(
    zip(
        """openings composition rooms wings decks finishes details linework roofview approach
        shade veranda sightlines orientation operable views screens boundaries spacing casing
        daylight recesses neighbours wing-links pediment projection streetRooms balance activity
        restyle proportions shortlist""".split(),
        range(66, 98),
        strict=True,
    )
)


ASSEMBLY = {"pediment": ("ridge-lock", "ridge-lock"), "wing-links": ("core", "join-demo")}


def implementation(r):
    key = r["module"]
    if key == "-":
        return "—"
    paths = [
        (key, f"../../tools/hybrid/fresh/synth/{key}.mjs"),
        (r["param"], f"../../tests/synthetic{TEST[key]}.test.mjs"),
    ]
    if key in ASSEMBLY:
        part, suite = ASSEMBLY[key]
        paths.append((part, f"../../tools/hybrid/fresh/synth/{part}.mjs"))
        paths.append(("Проверка сборки", f"../../tests/synthetic-{suite}.test.mjs"))
    day = EXPERIMENTS[key]
    paths.append((f"Опыт D{day}", f"d{day}.md"))
    for _, path in paths:
        if not (REPORT.parent / path).is_file():
            raise ValueError(path)
    return " · ".join(f"[{text}]({path})" for text, path in paths)


def card(r):
    methods = refs(s for s in r["extra"] if s["section"] == 1)
    context = refs(s for s in r["extra"] if s["section"] == 0 and s not in r["studies"])
    return [
        f"### {r['id']} · {r['question']}",
        "",
        f"- **{r['state']}** · {implementation(r)} · {r['limit']}.",
        f"- Условие · {r['condition']}",
        f"- Маршрут «{r['route']}» · {r['next_measure']}",
        f"- Основание вопроса · {r['basis']}",
        f"- {r['role']} · [Источник {r['primary']}](<{r['primary_url']}>)"
        f" · {r['locator']} · {r['observation']}.",
        f"- Решение для опыта · {r['transfer']}.",
        f"- Карточки · {refs(r['studies'])}",
        f"- Связанные работы · {context} · Методы · {methods}",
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
        "Связи карточек взяты из библиотеки. Дополнительный контекст и методы "
        "включают ссылки исходных протоколов и материалы "
        "для аналогий. [Сверка фрагментов](d98.md) даёт основание для каждого вопроса.",
        "Единицы счёта — вопросы. Связанные работы могут опираться на общие выборки.",
        "",
        "[Вопросы](../ijs/criteria.tsv) · [Протоколы](../ijs/routes.tsv) · "
        "[Связи с кодом](evidence-status.tsv) · "
        + " · ".join(f"[D{i}](d{i}.md)" for i in range(66, 98)),
        "",
        "Пересборка · `python -m tools.hybrid.fresh.evidence`.",
        "",
    ]
    for row in rows:
        out.extend(card(row))
    return "\n".join(out)


if __name__ == "__main__":
    REPORT.write_text(render(build()))
