"""Generate the interval appendix, with one common resampling unit per house."""

from pathlib import Path

from tools.hybrid.gf861.v3.analysis import summary

DOCS = Path("docs/hybrid/gf861/v3")
LABELS = {
    "b0": "B0",
    "random": "B_rand",
    "once": "Teacher 1",
    "agent": "Teacher + правки",
    "a": "A",
    "b": "B",
    "c": "C",
    "full": "Full",
    "oracle": "Oracle",
}
COLUMNS = [
    (
        "Выполнение задач",
        {
            "valid": "Сборка",
            "brief": "Доля условий",
            "full": "Полный бриф",
            "any": "≥1 допущен",
            "pair": "≥2",
            "triple": "≥3",
        },
    ),
    (
        "Переключения на доме",
        {
            "physical": "Свет",
            "style": "Стиль",
            "jointLight": "Свет + портфели",
            "jointStyle": "Стиль + портфели",
            "joint": "Успех",
            "both": "Обе пары",
        },
    ),
    (
        "Расход и разнообразие",
        {
            "first": "До полного решения",
            "pareto": "До попадания на фронт",
            "diversity": "Типов на дом",
        },
    ),
]


def display(x, digits):
    return f"{x:.{digits}f}".replace(".", ",")


def interval(values, units):
    mean, lo, hi = [display(x if units else 100 * x, 2 if units else 1) for x in values]
    return f"{mean} [{lo} … {hi}]"


def row(name, vals):
    return "| " + " | ".join([name, *vals]) + " |"


def table(title, fields, estimates):
    lines = [
        f"## {title}",
        "",
        row("Метод", fields.values()),
        row("---", [("---:") for _ in fields]),
    ]
    for k, outcomes in estimates.items():
        name = " − ".join(LABELS[s] for s in k.split("-"))
        units = "diversity" in fields
        lines.append(row(name, [interval(outcomes[x], units) for x in fields]))
    return lines + [""]


def main():
    report = summary.read(summary.ROOT / "summary.json")
    lines = [
        "# gf#861 v0.3 · Парные 95% интервалы",
        "",
        "[Проверено по summary.json] Фиксированная панель из 12 домов, по четыре запроса на дом. "
        "Общие 10 000 перевыборок домов с возвращением. Интервал от 2,5 до 97,5 перцентиля. "
        "В первых двух таблицах приведены проценты и разности в процентных пунктах. "
        "В последней таблице приведены попытки и число типов. "
        "При отсутствии решения расход равен 10. "
        "У одного дома несколько запросов зависимы. У Qwen "
        "только две отдельные пробы, без интервала.",
        "",
        "В A и C ранжировщик выключен, в A и B нет правок. Full использует четыре модели. "
        "Oracle заменяет текстовый энкодер эталонной разметкой. "
        "Переключение света требует одновременно "
        "изменения окон и разницы не менее 10 лк и 10 точек "
        "улицы. Стиль требует двух полных решений "
        "и изменения пластики. Успех требует переключения "
        "с портфелем по каждому запросу хотя бы одной пары.",
        "",
    ]
    for title, fields in COLUMNS:
        lines.extend(table(title, fields, report["estimates"]))
    (DOCS / "intervals.md").write_text("\n".join(lines))


if __name__ == "__main__":
    main()
