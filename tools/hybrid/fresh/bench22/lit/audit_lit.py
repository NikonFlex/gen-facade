"""Аудит локального указателя. Запуск из корня с PYTHONPATH=."""

import csv
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urldefrag

from tools.hybrid.fresh.library import GEN, IJS, literature, table

HERE = Path(__file__).resolve().parent
GF = Path("docs/hybrid/gf21")
AXES = dict(
    V="Объём и пропорции",
    R="Крыша",
    W="Окна",
    C="Композиция",
    E="Вход и доступ",
    M="Материалы",
    H="Иерархия и восприятие",
    S="Целостность",
)
MERGE = {
    "style:Y": "781:X2",
    "782:E026.1": "781:V04",
    "782:H012.1": "782:A002.1",
    "roof:A": "style:T",
    "window:A": "style:T",
}
ACADEMIC = "Публикация"
THESIS = "Университетская работа"
TEACHING = "Учебный материал"
OTHER = "Иное"
TEXT = "Фрагменты текста"
ABSTRACT = "Аннотация"
BACKGROUND = "Указатель или описание"


def category781(item):
    key = item["id"]
    if key in "RY07 V07 W06 G03 G09 G13 E4 S3 S5 S8".split():
        return THESIS
    if key in "RY09 RY11 RY16 RM01 RM09 W02 W05 W07 JD06 E6 U3 U4".split():
        return OTHER
    if item["status"] in {
        "Руководство",
        "Описание или архив",
        "Описание дома",
        "Интервью из архива",
    }:
        return OTHER
    return ACADEMIC


def depth781(item):
    if item["status"].startswith(ABSTRACT) or item["id"] in "S8 P1 C2 X1 X2 F1".split():
        return ABSTRACT
    if (
        item["status"] in {"Разделы текста", "Работа или статистика", "Расчёт"}
        or item["id"] == "S5"
    ):
        return TEXT
    return BACKGROUND


def base():
    for item in literature():
        yield (
            "781:" + item["id"],
            category781(item),
            depth781(item),
            item["meta"],
            item["links"][0][1],
            item["body"],
        )
    for row in table(GEN / "cards.tsv"):
        depth = dict(t=TEXT, a=ABSTRACT, d=BACKGROUND, f="Фрагмент выдачи или текста")[row["basis"]]
        kind = ACADEMIC
        if row["basis"] == "d" or row["hit"] == "G028.1":
            kind = OTHER
        elif row["hit"] == "F029.1":
            kind = THESIS
        elif "arxiv.org/" in row["url"]:
            kind = "Препринт"
        yield ("782:" + row["hit"], kind, depth, row["work"], row["url"], row["limit"])


def extra():
    for line in (GF / "style-literature.md").read_text().splitlines():
        m = re.match(r"- \*\*([A-Z]) · ID .*?\*\*\. \[(.*?)\]\((https?://[^)]+)\)\. (.+)", line)
        if m:
            key, title, url, note = m.groups()
            yield (
                "style:" + key,
                TEACHING if key in "AM" else ACADEMIC,
                ABSTRACT if key == "H" else TEXT,
                title,
                url,
                note,
            )
    for line in (GF / "roof-study.md").read_text().splitlines():
        m = re.match(r"- \*\*([A-Z])\*\* · (.*?)\[(.*?)\]\((https?://[^)]+)\)(.*)", line)
        if m:
            key, author, title, url, note = m.groups()
            yield (
                "roof:" + key,
                THESIS if key == "K" else ACADEMIC,
                TEXT,
                author + title,
                url,
                note.lstrip(", "),
            )
    yield from windows()


def windows():
    seen = set()
    for row in table(GF / "window-study.tsv"):
        key = row["source"]
        if key in seen:
            continue
        seen.add(key)
        name = dict(
            A="Arlet. Form and Detail in the Half-Timbered Architecture of Western Pomerania",
            U="UWE. Domestic Architecture 1700 to 1960",
            S="Fönster. Historik och råd vid renovering",
        )[key]
        yield (
            "window:" + key,
            dict(A=ACADEMIC, U=TEACHING, S=OTHER)[key],
            TEXT,
            name,
            row["url"],
            row["locator"],
        )


def validate(rows):
    grouped = {r["id"]: r["work"] for r in rows}
    links = {}
    if len(grouped) != len(rows) or not MERGE.items() <= grouped.items():
        raise ValueError("Повтор ID или потеря дубля")
    for row in rows:
        key, url = row["work"], urldefrag(row["url"])[0].rstrip("/")
        if grouped.get(key) != key or not url.startswith(("https://", "http://")):
            raise ValueError(row)
        if links.setdefault(url, key) != key:
            raise ValueError("Неучтённый дубль " + url)


def catalog():
    rows = [
        dict(
            id=key,
            work=MERGE.get(key, key),
            kind=kind,
            access=depth,
            title=title,
            url=url,
            note=note,
        )
        for key, kind, depth, title, url, note in (*base(), *extra())
    ]
    validate(rows)
    return rows


def check_predictions(rows):
    for col in ("id", "prediction", "question"):
        if len(set(r[col] for r in rows)) != len(rows):
            raise ValueError("Повтор " + col)
    if any(not all(r.values()) for r in rows):
        raise ValueError("Неполная гипотеза")


def hypotheses():
    routes = {r["id"]: r for r in table(IJS / "routes.tsv")}
    criteria = {r["id"]: r for r in table(IJS / "criteria.tsv")}
    questions = {r["id"]: r for r in table(GF / "evidence-questions.tsv")}
    rows = []
    for line in (HERE / "predictions.txt").read_text().splitlines():
        key, axis, phrase = line.split(" ", 2)
        if key in criteria:
            row = criteria[key]
            if routes[key]["question"] != row["question"]:
                raise ValueError(key)
            method = routes[key]["next_measure"]
            origin = "781"
        else:
            row = questions[key]
            method = row["size"] + " · " + row["count"] + " · " + row["limit"]
            origin = "825"
        rows.append(
            dict(
                id=origin + ":" + key,
                axis=AXES[axis],
                question=row["question"],
                prediction=phrase,
                condition=row["condition"],
                measurement=method,
                status="Поисковая гипотеза",
            )
        )
    check_predictions(rows)
    return rows


def directions():
    rows = []
    for r in table(GF / "style-literature.tsv"):
        plus = re.match(r"\+([\d,]+)", r["item_support"])
        if not plus:
            continue
        direct = plus[1].strip(",")
        if not set(direct.split(",")) < set(r["items"].split(",")):
            raise ValueError(r["id"])
        rows.append(
            dict(
                id=r["id"],
                label=r["label"],
                direct=direct,
                scope=r["scope"],
                claim=r["item_support"],
                limit=r["gaps"],
                source="style:" + r["sources"],
                url=r["url"],
                locator=r["locator"],
            )
        )
    return rows


def write(folder, name, rows):
    with (folder / (name + ".tsv")).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(folder):
    folder.mkdir(exist_ok=True, parents=True)
    records, tests, profiles = catalog(), hypotheses(), directions()
    for name, rows in [("sources", records), ("hypotheses", tests), ("directions", profiles)]:
        write(folder, name, rows)
    unique = [r for r in records if r["id"] == r["work"]]
    domain = [r for r in unique if not r["id"].startswith("782:")]
    summary: dict[str, object] = dict(
        entries=len(records),
        canonical=len(unique),
        aliases=MERGE,
        direction_ids=[r["id"] for r in profiles],
        axes=Counter(r["axis"] for r in tests),
        origins=Counter(r["id"].split(":")[0] for r in records),
    )
    for label, group in [("domain", domain), ("methods", [r for r in unique if r not in domain])]:
        summary[label] = {
            kind: Counter(r["access"] for r in group if r["kind"] == kind)
            for kind in sorted({r["kind"] for r in group})
        }
    (folder / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    import sys

    main(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE)
