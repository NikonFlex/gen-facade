"""Метаданные галереи отделены от тяжёлых видов выбранного проекта."""

from collections import Counter
from html import escape

from lume import contracts, data, pipeline
from lume.cad.model import Lighting
from lume.cad.palette import srgb
from lume.contracts.style_palettes import get_style_rule
from lume.contracts.style_registry import load_style_registry

from .gallery3d import GALLERY
from .viewer3d import viewer

DOWNLOADS = (
    "facade.svg",
    "site_plan.svg",
    "mesh.glb",
    "ar_sheet.pdf",
    "model.ifc",
    "drawing.dxf",
    "schedule.csv",
)
GROUPS = ("Геометрия", "Согласованность", "Запрос и палитра", "Гармония", "Свет, лк")
LIGHTS = dict(zip(Lighting, ("День", "Вечер", "Ночь"), strict=True))


def metrics(m):
    return (
        m.geometry.valid_ratio,
        m.consistency.consistency_score,
        m.alignment.alignment_score,
        m.harmony.oklch_harmony_score,
        m.novelty.total_flux_ulx / 1e6,
    )


def select(name, values, title, active=None):
    options = "".join(
        f'<option value="{key}" {"selected" if key == active else ""}>{escape(str(label))}</option>'
        for key, label in values.items()
    )
    return f'<label>{title}<select name="{name}">{options}</select></label>'


SHAPES = {
    data.Template.RECTANGLE: "Прямоугольник",
    data.Template.L: "L-контур",
    data.Template.T: "T-контур",
    data.Template.U: "U-контур",
    data.Template.BAY: "Эркер",
    data.Template.EXTENSION: "Пристройка",
}
ROOFS = {
    contracts.RoofKind.GABLE: "двускатная",
    contracts.RoofKind.HIP: "вальмовая",
    contracts.RoofKind.HALF_HIP: "полувальмовая",
    contracts.RoofKind.MANSARD: "мансардная",
    contracts.RoofKind.SHED: "односкатная",
    contracts.RoofKind.FLAT: "плоская",
}
TERRAIN = {
    contracts.TerrainMode.FLAT: "равнина",
    contracts.TerrainMode.GENTLE_SLOPE: "пологий склон",
    contracts.TerrainMode.TERRACED_SLOPE: "террасированный склон",
}


def controls(filters=False, style=1):
    styles = {x.profile_id: f"{x.profile_id} · {x.label}" for x in load_style_registry().profiles}
    groups = [
        ("style", styles, "Стиль"),
        ("contour", SHAPES, "Контур"),
        ("roof", ROOFS, "Крыша"),
    ]
    if filters:
        groups.extend(
            [
                ("storeys", {1: "1 эт.", 2: "2 эт."}, "Этажи"),
                ("attic", {1: "С мансардой", 0: "Без мансарды"}, "Мансарда"),
            ]
        )
    groups.append(("terrain", TERRAIN, "Рельеф"))
    return "".join(
        select(
            key,
            {"": "Все"} | opts if filters else opts,
            title,
            style if not filters and key == "style" else None,
        )
        for key, opts, title in groups
    )


def palette(rule):
    p = rule.palette
    samples = ((60, p.primary_color), (30, p.secondary_color), (10, p.accent_color))
    tags = "".join(
        f'<i style="width:{w}%;background:{srgb(c)}" title="{c}"></i>' for w, c in samples
    )
    return f'<div class="palette" aria-label="OKLCH 60-30-10">{tags}</div>'


def miniature(rule, roof=None):
    p = rule.palette
    roof = roof or rule.preferred_roofs[0]
    ridge = {"flat": "20,38 180,38", "shed": "20,18 180,38", "hip": "50,16 150,16"}
    shape = ridge[roof] if roof in ridge else "100,10"
    radius = 8 if "arched" in rule.preferred_window_shapes else 1
    bays = "".join(
        f'<rect x="{x}" y="57" width="21" height="27" rx="{radius}"/>' for x in (38, 66, 113, 141)
    )
    return f"""<svg class="mini" viewBox="0 0 200 112" aria-label="{rule.label}">
    <path d="M5 98H195" stroke="#90a19b"/>
    <path fill="{srgb(p.primary_color)}" d="M24 45H176V98H24Z"/>
    <polygon points="15,46 {shape} 185,46" fill="{srgb(rule.roof_color)}"/>
    <path fill="{srgb(p.secondary_color)}" d="M88 46H112V98H88Z"/>
    <path fill="{srgb(p.accent_color)}" d="M93 60H107V98H93Z"/>
    <g fill="#9eb6bd" stroke="{srgb(rule.frame_color)}" stroke-width="2">{bays}</g>
    </svg>"""


def decor_sources(h):
    counts = Counter(d.catalog_item_id for d in h.details.decor_placements)
    registry = load_style_registry()
    items = {item.item_id: item for item in registry.items}
    label = next(p.label for p in registry.profiles if p.profile_id == h.style_profile_id)
    anchor = f"src-{h.style_profile_id}-{label.lower().replace(' ', '-')}"
    source = (
        "https://github.com/NikonFlex/gen-facade/blob/"
        f"a4ee852f9ada57142d56e54b9c21d215bec41939/docs/research/styles.md#{anchor}"
    )
    rows = []
    for key, count in sorted(counts.items()):
        item = items[key]
        code = item.evidence_by_profile[str(h.style_profile_id)]
        rows.append(
            f"<tr><td>{escape(item.name)}</td>"
            f'<td style="white-space:nowrap">{count}</td><td>{code}</td>'
            f"<td>{escape(item.geometry_rule)}</td></tr>"
        )
    return f"""<details><summary>Основания для декора · {sum(counts.values())}</summary>
    <p>E — пример в источнике. V — отдельный вариант. H — гипотеза.
    ? — в реестре нет свидетельства для этого профиля. Это не запрет.</p>
    <p><a href="{escape(source)}" rel="noreferrer" target="_blank">Источники профиля ↗</a></p>
    <table><tr><th>Деталь</th><th style="white-space:nowrap">Шт.</th>
    <th style="white-space:nowrap">Код</th><th>Когда деталь исключают</th></tr>
    {"".join(rows)}</table></details>"""


def certificate(h):
    r = h.result
    scores = "".join(
        f"<span>{label} · {v:.2f}</span>"
        for label, v in zip(GROUPS, metrics(h.metrics), strict=True)
    )
    return (
        f'<p class="cert">{r.search_status.name} · Z- {r.z_minus:.3g} · '
        f"Z+_mask {h.z_plus_mask:.3g} · Z+_max {r.z_plus_max:.3g}</p>"
        f'<div class="scores">{scores}</div>'
        "<p>Запрос и палитра оцениваются по параметрам проекта. "
        "Свет суммируется по проёмам. Нет сравнения с TRAIN.</p>"
        f"{decor_sources(h)}"
    )


def _stage(key, mode):
    return f"""<div class="mini-stage">
    <canvas class="mini3d" width="640" height="480" data-slot="{key}"
    data-src="/studio/mesh/{key}?lighting={mode}" tabindex="0"
    aria-label="Модель дома № {key}. Shift для сдвига, колесо после клика для зума"></canvas>
    <span>3D · крутите мышью</span><div>
    <button type="button" data-zoom="1.2" title="Приблизить">＋</button>
    <button type="button" data-zoom="0.833333" title="Отдалить">－</button>
    <button type="button" class="mini-reset" data-reset="{key}"
    title="Сбросить ракурс">↺</button></div></div>"""


def _card(h, mode):
    i = h.style_profile_id
    if isinstance(h, pipeline.GallerySlot):
        key, recipe, terrain = h.slot_id, h.options.recipe, h.options.terrain_mode
    else:
        key, recipe, terrain = str(i), h.rich_case.case.recipe, h.terrain_mode
    shape, roof = recipe.template, recipe.roof
    url = f"/studio?house={key}&amp;lighting={mode}"
    attic = " + мансарда" if recipe.has_attic else ""
    return f"""<article data-profile="{i}" data-style="{i}" data-contour="{shape}"
    data-roof="{roof}" data-terrain="{terrain}" data-storeys="{recipe.full_storeys}"
    data-attic="{int(recipe.has_attic)}">
    {_stage(key, mode)}
    <div class="caption"><h3><a href="{url}"><small>№ {int(key):03} · </small>
    {escape(h.style_label)}</a></h3>
    <b>{recipe.full_storeys} эт.{attic}</b> {SHAPES[shape]}
    <p>{ROOFS[roof].capitalize()} · {TERRAIN[terrain]}</p>
    {palette(get_style_rule(i))}
    <a class="open" href="{url}">Открыть проект и ГОСТ А3 ↗</a></div></article>"""


def create_form():
    return f"""<details><summary>＋ Создать дом</summary>
    <form data-api="/studio/create">{controls()}
    {select("priority", {v: v for v in contracts.YardPriority}, "Приоритет двора")}
    <label>Описание<input name="brief" placeholder="Два этажа, стиль 8"></label>
    <button>Создать</button></form></details>"""


def lighting(key, mode):
    return (
        '<div class="tools">'
        + "".join(
            f'<a class="{"active" if v == mode else ""}" href="?{key}lighting={v}">{title}</a>'
            for v, title in LIGHTS.items()
        )
        + "</div>"
    )


def gallery(items, mode, slots=""):
    query = f"slots={escape(slots)}&amp;" if slots else ""
    cards = "".join(_card(h, mode) for h in items)
    script = f'<script type="text/javascript">{GALLERY}</script>' if cards else ""
    count = f'<span id="shown-count" aria-live="polite">{len(items)}</span> из {len(items)}'
    return f"""<div class="row heading"><h2>Галерея домов · {count}</h2>
    {lighting(query, mode)}{create_form()}</div>
    <form id="filters">{controls(True)}<button type="reset">Сбросить</button></form>
    <p class="hint">Палитра OKLCH 60-30-10 · Колесо после клика — зум · Shift — сдвиг</p>
    <section class="grid gallery" data-mode="{mode}">{cards}</section>
    {script}"""


def yard(item):
    layout = item.rich_case.yard
    rows = "".join(
        f"<tr><th>{'✓ ' if c.option_id == layout.chosen_option_id else ''}{c.option_id}"
        f"</th><td>{c.direct_sun_pct:.1f}</td><td>{c.path_length_m:.1f}</td>"
        f"<td>{c.street_visibility_pct:.1f}</td><td>{c.window_view_pct:.1f}</td></tr>"
        for c in layout.candidates
    )
    return (
        f"<h3>Двор · {layout.priority}</h3><table><tr><th>Площадка</th><th>солнце %</th>"
        f"<th>путь м</th><th>улица %</th><th>обзор %</th></tr>{rows}</table>"
    )


def editing_forms(item, key):
    styles = {p.profile_id: p.label for p in load_style_registry().profiles}
    roofs = {v: v for v in contracts.RoofKind}
    hidden = f'<input type="hidden" name="house_id" value="{key}">'
    slots = "".join(
        f'<label><input type="checkbox" name="pinned_slot_ids" value="{f.slot_id}">'
        f"{f.opening_id}</label>"
        for f in item.rich_case.case.grid.slot_frames
    )
    return f"""<details><summary>Изменить стиль и закрепить проёмы</summary>
    <form data-api="/studio/restyle">{hidden}
    {select("style", styles, "Стиль", item.style_profile_id)}
    <button>Переодеть</button></form><form data-api="/studio/pin">{hidden}
    {select("roof", roofs, "Крыша", item.roof_kind)}{slots}
    <button>Применить с замками</button></form></details>"""


def drawing(payload):
    svg = payload.decode()
    return '<div class="drawing">' + svg[svg.index("<svg") :] + "</div>"


def project(item, key, mode, views):
    path = f"/artifacts/{key}/"
    links = "".join(
        f'<a href="{path}{name}?lighting={mode}" download>{name} ↓</a>' for name in DOWNLOADS
    )
    return f"""<div class="row"><h2><a href="/studio">←</a> {item.style_label}</h2>
    {lighting(f"house={key}&amp;", mode)}</div>
    <p>{item.rich_case.case.recipe.template} / {item.roof_kind} / {item.terrain_mode}
    · {item.full_storeys} эт. · {item.house_id}</p>
    {viewer(item, path + "mesh.glb?lighting=" + mode, mode)}
    {editing_forms(item, key)}<div class="tools">{links}</div>
    <section class="pair"><article><h2>Развёртки фасадов</h2>
    {drawing(views["facade.svg"])}{certificate(item)}</article>
    <article><h2>Генплан участка</h2>{drawing(views["site_plan.svg"])}{yard(item)}
    </article></section>"""
