"""Static, offline presentation. Never embed markup supplied by the user."""

from html import escape

from .report import PROFILE, Report

_STYLE = """
*{box-sizing:border-box}body{max-width:1160px;margin:auto;padding:3vw;background:#f4f4ef;
color:#193736;font:16px/1.45 system-ui}h1{font-size:clamp(24px,4vw,36px);margin:10px 0}
header,section,figure{border-radius:16px;background:white;padding:18px;margin:12px 0}
small,figcaption{color:#587071}main{display:grid;grid-template-columns:repeat(auto-fit,
minmax(min(290px,100%),1fr));gap:10px}figure{margin:0}svg{width:100%;height:174px}
.PASS{color:#08724b}.FAIL{color:#b33724}.UNKNOWN{color:#88600b}.NOT_APPLICABLE{color:#646868}
article{display:flex;gap:14px;justify-content:space-between;border-top:1px solid #e6eceb;
padding:12px 0;overflow-wrap:anywhere}article>div+div{min-width:105px;text-align:right}
details{margin-top:14px}summary{cursor:pointer}b{font-variant-numeric:tabular-nums}
p{margin:5px 0}code{color:#617479}section h3{margin:0 0 10px}
"""
_LABELS = {
    "PASS": "Выполнено",
    "UNKNOWN": "Мало данных",
    "FAIL": "Отклонение",
    "INFO": "Измерение",
    "NOT_APPLICABLE": "Неприменимо",
}
_COLORS = {"window": "#82c4d2", "door": "#af6746", "garage_door": "#63717c", "blind": "#245044"}


def _poly(points, color):
    coords = " ".join(f"{x},{y}" for x, y in points)
    return f'<polygon points="{coords}" fill="{color}" stroke="#536863"/>'


def _wall(w, flagged):
    outline = w.outline or [(0, 0), (w.width, 0), (w.width, w.height), (0, w.height)]
    peak = max(w.height, max(y for x, y in outline))
    pad = w.width * 0.05
    parts = [
        f"<figure><figcaption>Сторона {escape(w.id)}</figcaption>",
        f'<svg viewBox="{-pad} {-peak - pad} {w.width + 2 * pad} {peak + 2 * pad}">',
        f'<g transform="scale(1,-1)" stroke-width="{w.width / 450}">',
        _poly(outline, "#efe6d6"),
    ]
    parts.extend(_poly(z.polygon, z.color or "#e3daca") for z in w.zones or [])
    for e in w.elements or []:
        stroke = "#dc3214" if (w.id, e.id) in flagged else "#293e41"
        fill = e.color or _COLORS.get(e.type, "#fff9eb")
        title = escape(f"{e.id} · {e.type}")
        parts.append(
            f'<rect x="{e.x}" y="{e.y}" width="{e.width}" height="{e.height}" '
            f'fill="{fill}" fill-opacity=".72" stroke="{stroke}" '
            f'stroke-width="{w.width / 230}"><title>{title}</title></rect>'
        )
    return "".join(parts) + "</g></svg></figure>"


def _result(c, out):
    info = "Обязательная" if c.hard else "Диагностика"
    label = _LABELS[out.status]
    amount = f"{out.value:.4g}" if isinstance(out.value, float) else str(out.value)
    value = escape(f"{amount} {c.unit}") if out.value is not None else "—"
    issues = []
    for issue in out.issues:
        address = " · ".join(i for i in [issue.wall, *issue.elements, issue.message] if i)
        issues.append(f"<p>{escape(address)}</p>")
    return (
        f"<article><div>{escape(c.title)}<br><small>{info} · {escape(c.id)} "
        f"v{escape(c.version)}</small>{''.join(issues)}</div><div><b>{value}</b>"
        f'<br><small class="{out.status}">{label}</small></div></article>'
    )


def render(report: Report) -> str:
    house = report.context.house
    title = escape(house.id)
    flagged = {
        (issue.wall, e)
        for o in report.checks.values()
        if o.status == "FAIL"
        for issue in o.issues
        for e in issue.elements
    }
    walls = "".join(_wall(w, flagged) for w in house.walls)
    summary = report.summary
    blocks = {"FAIL": [], "PASS": [], "INFO": [], "UNKNOWN": [], "NOT_APPLICABLE": []}
    for c in report.definitions:
        result = report.checks[c.id]
        blocks[result.status].append(_result(c, result))
    sections = []
    for status, rows in blocks.items():
        if not rows:
            continue
        heading = f"{_LABELS[status]} · {len(rows)}"
        content = "".join(rows)
        if status in {"NOT_APPLICABLE", "UNKNOWN"}:
            content = f"<details><summary>{heading}</summary>{content}</details>"
        else:
            content = f"<h3>{heading}</h3>{content}"
        sections.append(f"<section>{content}</section>")
    task = escape(report.context.task.model_dump_json(exclude_defaults=True))
    return f"""<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FacadeBench · {title}</title><style>{_STYLE}</style><body>
<header><small>{PROFILE} · {house.unit}</small><h1>{title}</h1>
<p>Технический итог <b class="{report.status}">{report.status}</b>
 · Есть данные для {summary["observed"]} из {summary["applicable"]} применимых проверок</p>
<p>Итог учитывает обязательные проверки. Без проверяемого задания успех не присваивается.
Диагностика не оценивает красоту или безопасность здания.</p>
<details><summary>Задание</summary><code>{task}</code></details></header>
<main>{walls}</main><small>Проекции стен без крыши. Красным выделены элементы
с отклонениями. Наведите курсор на элемент, чтобы увидеть его ID.</small>
{"".join(sections)}</body></html>"""
