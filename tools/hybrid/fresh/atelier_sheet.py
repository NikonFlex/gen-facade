"""D34. Автономная таблица совпадений и исходных вопросов для серии D28."""

import csv
import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .atelier import DEST, REPORT, STYLES


def read(path):
    with Path(path).open(encoding="utf-8") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def workbook():
    book = Workbook()
    sheet = book.active
    sheet.title = "320 домов"
    refs = book.create_sheet("85 вопросов")
    props = json.loads((DEST / "rules.json").read_text())
    codes = sorted(props)
    data = read(REPORT / "atelier-rules.tsv")
    sheet.append(["Дом", "Вариант", "Совпало", "Проверено", "Иначе", "Неприменимо", *codes])
    marks = {"NA": "—", "1": "Да", "0": "Иначе"}
    for row in data:
        sheet.append(
            [
                row["id"],
                STYLES[int(row["id"][-1]) - 1],
                *(int(row[k]) for k in ("match", "checked", "different", "inapplicable")),
                *(marks[row[c]] for c in codes),
            ]
        )
    refs.append(
        [
            "Код",
            "Вопрос из картотеки",
            "Что проверяли в этой серии · допуск 1 мм",
            "Совпало",
            "Проверено",
            "Что нужно для исследования вопроса",
        ]
    )
    questions = dict(
        line.split(" ", 1)
        for line in Path("tools/hybrid/fresh/questions_ru.txt").read_text().splitlines()
    )
    for item in read("docs/ijs/routes.tsv"):
        c = item["id"]
        refs.append(
            [
                c,
                questions[c],
                props.get(c, "Не проверяли"),
                sum(r[c] == "1" for r in data) if c in props else None,
                sum(r[c] != "NA" for r in data) if c in props else None,
                item["next_measure"],
            ]
        )
    for ws, widths, freeze in [
        (sheet, [10, 26, 13, 16, 11, 18] + [10] * len(codes), "C2"),
        (refs, [9, 51, 48, 13, 16, 53], "B2"),
    ]:
        ws.freeze_panes = freeze
        ws.auto_filter.ref = ws.dimensions
        for i, width in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = width
        for i, cells in enumerate(ws.rows, 1):
            ws.row_dimensions[i].height = 38 if i == 1 else 98 if ws == refs else 20
            for cell in cells:
                cell.alignment = Alignment(wrap_text=True, vertical="center")
                cell.font = Font(
                    name="Calibri", size=11, bold=i == 1, color="FFFFFF" if i == 1 else "173934"
                )
                color = {"Да": "D4EBDA", "Иначе": "F8E5CD", "—": "EAEEEE"}.get(
                    cell.value, "F3F7F5" if i % 2 == 0 else "FFFFFF"
                )
                cell.fill = PatternFill("solid", fgColor="193935" if i == 1 else color)
    add_notes(book, questions)
    return book


def add_notes(book, questions):
    notes = book.create_sheet("Как применены карточки", 0)
    notes.append(
        [
            "Дом",
            "Вариант",
            "Код",
            "Исходный вопрос",
            "Ракурс",
            "Связь",
            "Как устроен дом · авторский разбор по коду",
        ]
    )
    for key, cards in json.loads((DEST / "decisions.json").read_text()).items():
        for card in cards:
            notes.append(
                [
                    key,
                    STYLES[int(key[-1]) - 1],
                    card["code"],
                    questions[card["code"]],
                    ["Объём", "Улица", "Справа", "Сад"][card["view"]],
                    card["kind"],
                    card["text"],
                ]
            )
    for i, width in enumerate([10, 25, 8, 42, 12, 22, 72], 1):
        notes.column_dimensions[get_column_letter(i)].width = width
    for i, cells in enumerate(notes.rows, 1):
        notes.row_dimensions[i].height = 35 if i == 1 else 112
        for cell in cells:
            cell.alignment = Alignment(wrap_text=True, vertical="center")
            cell.font = Font(
                name="Calibri", size=11, bold=i == 1, color="FFFFFF" if i == 1 else "173934"
            )
            cell.fill = PatternFill(
                "solid",
                fgColor="193935" if i == 1 else "E1F0EA" if ((i - 2) // 6) % 2 else "FAF8EF",
            )
    notes.freeze_panes = "D2"
    notes.auto_filter.ref = notes.dimensions
    book.active = 0


if __name__ == "__main__":
    workbook().save(DEST / "atelier-rules.xlsx")
