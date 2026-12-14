"""Выгрузка листа фасадов в DXF (gf#402): объекты листа — слоями по классам, цвета из палитры,
файл читается обратно `ezdxf`, CLI и смотрелка отдают тот же лист."""

import importlib
import subprocess  # noqa: S404 — только node по своему файлу
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from genfacade import cli, config, pipeline
from genfacade.datasets.synthetic import build
from genfacade.render.svg import pen_for, sheet_svg
from genfacade.schema import (
    ElementClass,
    OpeningVariant,
    Refusal,
    VariantKind,
)
from genfacade.viewer.app import create_app

LAYERS = ("WALLS", "WINDOWS", "DOORS", "FINISH", "ANNOTATIONS")
DOORS = (ElementClass.DOOR, ElementClass.GARAGE_DOOR)


def _number(sheet, kinds: tuple[ElementClass, ...]) -> int:
    return len([el for fac in sheet.facades for el in fac.elements if el.cls in kinds])


def _open(value, path: Path, ezdxf):
    """Текст, байты или готовый чертёж → прочитанный обратно файл DXF."""
    if hasattr(value, "saveas"):
        value.saveas(str(path))
    elif isinstance(value, bytes):
        path.write_bytes(value)
    else:
        path.write_text(str(value))
    return ezdxf.readfile(str(path))


def _valid(doc) -> None:
    """Файл без ошибок проверки, R2010+ и единицы — метры."""
    auditor = doc.audit()
    assert not auditor.has_errors, auditor.errors
    assert int(doc.dxfversion.removeprefix("AC")) >= 1024, doc.dxfversion
    assert doc.header["$INSUNITS"] == 6


def _on_layer(doc, name: str) -> list:
    return [e for e in doc.modelspace() if e.dxf.layer == name]


def _layers(doc) -> None:
    names = {layer.dxf.name for layer in doc.layers}
    assert set(LAYERS) <= names, names
    for name in LAYERS:
        assert _on_layer(doc, name), name


def _counts(doc, sheet) -> None:
    """Окон и дверей в DXF — столько же, сколько на листе."""
    assert len(_on_layer(doc, "WINDOWS")) == _number(sheet, (ElementClass.WINDOW,))
    assert len(_on_layer(doc, "DOORS")) == _number(sheet, DOORS)


def _points(entity) -> list[tuple[float, float]]:
    kind = entity.dxftype()
    if kind == "LWPOLYLINE":
        return [tuple(p[:2]) for p in entity.get_points("xy")]
    if kind == "POLYLINE":
        return [(v.dxf.location.x, v.dxf.location.y) for v in entity.vertices]
    if kind == "LINE":
        return [(entity.dxf.start.x, entity.dxf.start.y),
                (entity.dxf.end.x, entity.dxf.end.y)]
    if kind in ("SOLID", "TRACE"):
        return [tuple(getattr(entity.dxf, f"vtx{i}")[:2]) for i in range(4)]
    if kind == "HATCH":
        return [p for child in entity.virtual_entities() for p in _points(child)]
    return []


def _size(points: list[tuple[float, float]]) -> tuple[float, float]:
    xs = [x for x, _ in points]
    ys = [y for _, y in points]
    return max(xs) - min(xs), max(ys) - min(ys)


def _has_size(doc, layer: str, width: float, height: float) -> bool:
    for entity in _on_layer(doc, layer):
        points = _points(entity)
        if points and abs(_size(points)[0] - width) < 1e-6 and abs(
                _size(points)[1] - height) < 1e-6:
            return True
    return False


def _true_colors(doc) -> set[int]:
    return {int(e.dxf.true_color) for e in doc.modelspace()
            if e.dxf.hasattr("true_color")}


def _rgb(color: str) -> int:
    return int(color[1:], 16)


def _check(doc, sheet) -> None:
    _valid(doc)
    _layers(doc)
    _counts(doc, sheet)


def _check_file(path: Path, sheet, ezdxf) -> None:
    _check(ezdxf.readfile(str(path)), sheet)


def _check_dxf_button(tmp_path: Path) -> None:
    """Кнопка «DXF» — ссылка на лист шага 6 и `null` на других шагах или без листа."""
    static = Path(__file__).parents[2] / "genfacade" / "viewer" / "static" / "dxf_button.js"
    module = static.as_uri()
    script = tmp_path / "dxf_button_check.mjs"
    script.write_text("\n".join([
        'import assert from "node:assert/strict";',
        'globalThis.document = {',
        '  createElement(tag) {',
        '    return {',
        '      tagName: tag.toUpperCase(), attributes: {},',
        '      setAttribute(name, value) { this.attributes[name] = String(value); },',
        '      getAttribute(name) { return this.attributes[name] ?? null; },',
        '    };',
        '  },',
        '};',
        f'const {{ dxfButton }} = await import("{module}");',
        'const attr = (node, name) => node.getAttribute?.(name) ?? node[name];',
        'const runId = "run 1/dom";',
        'const link = dxfButton(6, { sheet_json: "06_sheet.json" }, runId, document);',
        'assert.ok(link, "кнопка DXF на шаге 6");',
        'assert.equal(link.tagName, "A");',
        'assert.equal(attr(link, "href"), "/api/runs/run%201%2Fdom/sheet.dxf");',
        'assert.equal(attr(link, "download"), "run 1/dom.dxf");',
        'assert.equal(dxfButton(5, { sheet_json: "06_sheet.json" }, runId, document), null);',
        'assert.equal(dxfButton(6, {}, runId, document), null);',
    ]) + "\n")
    got = subprocess.run(["node", str(script)], capture_output=True, text=True)  # noqa: S603, S607
    assert got.returncode == 0, got.stdout + got.stderr


@pytest.mark.slow
def test_dxf_export_cli_and_viewer(house, cfg, tmp_path):
    """Готово, когда (gf#402): лист простого дома выгружается в DXF R2010+ в метрах, читается
    обратно `ezdxf` без ошибок, слои классов на месте, окон и дверей — как на листе, цвета — из
    палитры; нестандартное окно даёт один видимый контур на `WINDOWS`, стык кровли — на `WALLS`;
    CLI и смотрелка отдают этот же файл, кнопка «DXF» стоит у листа."""
    from genfacade.render.dxf import sheet_dxf, svg_to_dxf
    ezdxf = importlib.import_module("ezdxf")  # после модуля экспорта: на RED маркер — он

    text = sheet_dxf(house, cfg)
    doc = _open(text, tmp_path / "sheet.dxf", ezdxf)
    _check(doc, house)
    assert _has_size(doc, "WALLS", 10.0, 3.25)
    palette = pen_for(house, cfg).colors
    colors = _true_colors(doc)
    assert _rgb(palette["main"]) in colors
    assert _rgb(palette["trim"]) in colors

    run = tmp_path / "run-1"
    run.mkdir()
    pipeline.finish(house, run, cfg, {})
    from_svg = _open(svg_to_dxf((run / pipeline.SHEET).read_text()),
                     tmp_path / "from-svg.dxf", ezdxf)
    _check(from_svg, house)

    by_default = cli.dxf(cli._parser().parse_args(["dxf", str(run)]))
    assert by_default == run / "sheet.dxf"
    _check_file(by_default, house, ezdxf)
    custom = tmp_path / "custom.dxf"
    out = cli.dxf(cli._parser().parse_args(["dxf", str(run), "-o", str(custom)]))
    assert out == custom
    _check_file(custom, house, ezdxf)

    runs = tmp_path / "runs"
    http_run = runs / "run-http"
    http_run.mkdir(parents=True)
    site = tmp_path / "site"
    site.mkdir()
    (site / "viewer.toml").write_text(
        f'[paths]\nruns_dir = "{runs}"\nplans_dirs = []\n')
    (site / "data.toml").write_text(f'[paths]\nsamples_dir = "{tmp_path / "samples"}"\n')
    site_cfg = config.load(site)
    pipeline.finish(house, http_run, site_cfg, {})
    client = TestClient(create_app(site_cfg))
    got = client.get(f"/api/runs/{http_run.name}/sheet.dxf")
    assert got.status_code == 200
    assert "attachment" in got.headers["content-disposition"]
    assert f'filename="{http_run.name}.dxf"' in got.headers["content-disposition"]
    _check(_open(got.content, tmp_path / "http.dxf", ezdxf), house)
    assert client.get("/api/runs/nope/sheet.dxf").json()["detail"]["code"] == Refusal.NO_RUN
    empty = runs / "empty-run"
    empty.mkdir()
    (empty / pipeline.META).write_text('{"steps": []}')
    missing = client.get(f"/api/runs/{empty.name}/sheet.dxf")
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == Refusal.NO_SHEET

    sheet = build.sample(2, cfg).sheet
    facades = list(sheet.facades)
    k = next(i for i, f in enumerate(facades)
             if any(e.cls is ElementClass.WINDOW for e in f.elements))
    elements = list(facades[k].elements)
    i = next(i for i, e in enumerate(elements) if e.cls is ElementClass.WINDOW)
    elements[i] = elements[i].model_copy(update={
        "variant": OpeningVariant(kind=VariantKind.ARCH, cols=2, rows=2)})
    facades[k] = facades[k].model_copy(update={"elements": elements})
    shaped = sheet.model_copy(update={"facades": facades})
    svg = sheet_svg(shaped, cfg)
    assert '<polyline class="outline joint"' in svg
    assert svg.count('class="window-shape"') == 1
    shaped_doc = _open(svg_to_dxf(svg), tmp_path / "shaped.dxf", ezdxf)
    _check(shaped_doc, shaped)
    windows = _on_layer(shaped_doc, "WINDOWS")
    assert any(len(_points(e)) > 4 for e in windows)
    assert any(len(_points(e)) == 2 for e in _on_layer(shaped_doc, "WALLS"))

    _check_dxf_button(tmp_path)
