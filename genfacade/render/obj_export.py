"""Фасады на 3D-модели дома: `.obj` + `.mtl` с UV-текстурами стен (gf#393).

Егор 09.11: фасады лепятся на готовый объём дома, а не только на лист. Каждая стена листа
рисуется своим SVG (`render/svg.facade_svg`) и кладётся текстурой на вертикальные грани исходного
меша: вершина грани получает u по расстоянию вдоль стороны от её левого края и v по высоте от
земли до карниза — так же, как оси листа (`render/svg.py`). Грани не стен (крыша, перекрытия)
остаются без текстуры: их объём строит сама 3D-модель. Исходного меша нет — объём стен строится
по контуру плана, чтобы проверить UV без модели.

Метры плана, y вверх, как у дома объёмом; ось вверх меша — `plan/mesh3d.Up`. Готовый файл
открывается в Blender, Three.js и любом вьювере OBJ/MTL.
"""

from pathlib import Path
from typing import NamedTuple

import numpy
from PIL import Image, ImageDraw

from genfacade.config import Config
from genfacade.plan import mesh3d
from genfacade.render.preview import to_png
from genfacade.render.svg import Pen, facade_svg, pen_for
from genfacade.schema import EPS, FacadeSheet, SideFacade
from genfacade.unfold import plan_corners

WALL_TOL_M = 0.5   # насколько грань меша может отстоять от линии стороны: толщина стены и шум
LENGTH_TOL_M = 1e-3  # длины стороны листа и геометрии: углы контура округлены до микрона
MTL_NAME = "house.mtl"
OBJ_NAME = "house.obj"
PLAIN = "body"     # материал граней без текстуры: крыша, перекрытия


class MeshSource(NamedTuple):
    """Исходный меш, на который лепятся фасады: файл и его вертикаль."""

    path: Path
    up: mesh3d.Up = mesh3d.Up.AUTO


class Exported(NamedTuple):
    """Что записано: пути `.obj`, `.mtl` и текстур стен в порядке сторон."""

    obj: Path
    mtl: Path
    textures: list[Path]


class _Face(NamedTuple):
    """Грань OBJ: вершины в метрах, UV на текстуре (нет — без развёртки) и материал."""

    vertices: list[tuple[float, float, float]]
    uvs: list[tuple[float, float]] | None
    material: str


class _Side(NamedTuple):
    """Сторона в плане: начало, направление обхода и наружная нормаль."""

    index: int
    p: numpy.ndarray
    d: numpy.ndarray
    normal: numpy.ndarray
    length: float


def apply_facades_to_obj(sheet: FacadeSheet, cfg: Config, out_dir: Path,
                         source: MeshSource | None = None) -> Exported:
    """Стены листа → текстуры и `.obj`/`.mtl`; source — исходный меш, иначе объём по плану.

    В исходном меше текстурой ложатся только вертикальные грани наружных стен; остальные грани
    (крыша, перекрытия, внутренние стены) остаются как были. Объём без меша — прямоугольники стен
    по контуру плана.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    pen = pen_for(sheet, cfg)
    textures = [_texture(f, k, pen, cfg, out_dir) for k, f in enumerate(sheet.facades)]
    if source is not None:
        house = mesh3d.load(source.path, source.up)
        plan, _ = mesh3d.plan_from_mesh(house)
        faces = _mesh_faces(sheet, _sides(sheet, plan.outline), house)
    else:
        faces = _plan_faces(sheet, _sides(sheet, plan_corners([f.side for f in sheet.facades])))
    obj, mtl = out_dir / OBJ_NAME, out_dir / MTL_NAME
    _write_mtl(mtl, textures, cfg)
    _write_obj(obj, faces)
    return Exported(obj, mtl, textures)


def _sides(sheet: FacadeSheet, corners: list[tuple[float, float]]) -> list[_Side]:
    """Стороны листа в плане; левый край фасада снаружи — конец стороны (угол k+1).

    Контур — в координатах геометрии: у исходного меша это его собственные метры, у объёма по
    плану — рамка `plan_corners`. Длины сверяются с листом: чужой меш — не молча кривая текстура.
    """
    found = []
    for k, facade in enumerate(sheet.facades):
        p = numpy.array(corners[k], dtype=float)
        q = numpy.array(corners[(k + 1) % len(corners)], dtype=float)
        length = float(numpy.linalg.norm(q - p))
        if abs(length - facade.side.length_m) > LENGTH_TOL_M:
            raise ValueError(f"сторона {k}: длина в геометрии {length:.3f} м, на листе "
                             f"{facade.side.length_m:.3f} м — лист не от этой модели")
        d = (q - p) / length
        found.append(_Side(k, p, d, numpy.array(facade.side.orientation, dtype=float), length))
    return found


def _fallback_png(facade: SideFacade, pen: Pen, png: Path, width_px: int) -> None:
    """Простой растр стены через Pillow, когда в системе нет `rsvg-convert`."""
    length = max(facade.side.length_m, EPS)
    top = max((y for _, y in facade.silhouette), default=facade.eaves_m) or 1.0
    height_px = max(1, round(width_px * top / length))
    img = Image.new("RGB", (width_px, height_px), pen.cfg.library.fill.other)
    draw = ImageDraw.Draw(img)
    sx, sy = width_px / length, height_px / top
    for elem in facade.elements:
        box = [elem.x_m * sx, (top - elem.y_m - elem.h_m) * sy,
               (elem.x_m + elem.w_m) * sx, (top - elem.y_m) * sy]
        draw.rectangle(box, fill=pen.cfg.library.fill.glass)
    img.save(png)


def _texture(facade: SideFacade, k: int, pen: Pen, cfg: Config, out_dir: Path) -> Path:
    """Текстура стены: SVG листа этой стены и его PNG для `.mtl`."""
    svg = out_dir / f"wall_{k:02d}.svg"
    png = out_dir / f"wall_{k:02d}.png"
    svg.write_text(facade_svg(facade, pen))
    if not to_png(svg, png, cfg.sheet.preview.width_px):
        _fallback_png(facade, pen, png, cfg.sheet.preview.width_px)
    return png


def _top(facade: SideFacade) -> float:
    """Верх текстуры стены — верх силуэта: у стены с фронтоном он выше карниза."""
    if not facade.silhouette:
        raise ValueError(f"сторона {facade.side.index}: лист не развёрнут — нет силуэта стены")
    return max(y for _, y in facade.silhouette)


def _plan_faces(sheet: FacadeSheet, sides: list[_Side]) -> list[_Face]:
    """Стены объёмом по плану: четырехугольник стороны от земли до верха её текстуры."""
    faces = []
    for side, facade in zip(sides, sheet.facades, strict=True):
        top = _top(facade)
        left, right = side.p + side.d * side.length, side.p
        faces.append(_Face(
            vertices=[(left[0], 0.0, left[1]), (right[0], 0.0, right[1]),
                      (right[0], top, right[1]), (left[0], top, left[1])],
            uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
            material=_material(side.index)))
    return faces


def _mesh_faces(sheet: FacadeSheet, sides: list[_Side], house: mesh3d.Mesh) -> list[_Face]:
    """Грани исходного меша: вертикальные наружные — с текстурой стены, прочие — как есть."""
    i_along, i_across, i_up = mesh3d.axes(house.up)
    ground = float(house.vertices[:, i_up].min())
    faces = []
    for triangle in house.vertices[house.triangles]:
        normal = numpy.cross(triangle[1] - triangle[0], triangle[2] - triangle[0])
        size = float(numpy.linalg.norm(normal))
        if size <= EPS or abs(float(normal[i_up])) / size >= mesh3d.FLAT_COS:
            faces.append(_plain(triangle))  # крыша, перекрытие, скат — не стена
            continue
        side = _match(triangle, normal, (i_along, i_across), sides)
        if side is None:
            faces.append(_plain(triangle))
            continue
        top = _top(sheet.facades[side.index])
        faces.append(_Face(
            vertices=[tuple(point) for point in triangle],
            uvs=[_uv(point, side, top, ground, (i_along, i_across, i_up)) for point in triangle],
            material=_material(side.index)))
    return faces


def _match(triangle: numpy.ndarray, normal: numpy.ndarray, axes: tuple[int, int],
           sides: list[_Side]) -> _Side | None:
    """Сторона, на грани которой лежит треугольник; None — грань не стена дома.

    Выбирается по близости грани к линии стороны, а не по направлению нормали: у реальных мешей
    обход граней бывает внутрь. Направление — только разрешение ничьей: наружу лучше, чем внутрь.
    """
    i_along, i_across = axes
    length = float(numpy.linalg.norm(normal))
    if length <= EPS:
        return None
    flat = numpy.array((normal[i_along], normal[i_across])) / length
    centroid = triangle[:, (i_along, i_across)].mean(axis=0)
    best, score = None, None
    for side in sides:
        rel = centroid - side.p
        depth = float(rel @ side.normal)
        t = float(rel @ side.d)
        if not -WALL_TOL_M <= depth <= WALL_TOL_M or not -WALL_TOL_M <= t <= side.length:
            continue
        key = (abs(depth), -float(flat @ side.normal))
        if score is None or key < score:
            best, score = side, key
    return best


def _uv(point: numpy.ndarray, side: _Side, top: float, ground: float,
        axes: tuple[int, int, int]) -> tuple[float, float]:
    """UV вершины: u от левого края стороны, v от земли до верха текстуры; за текстуру — край."""
    i_along, i_across, i_up = axes
    rel = numpy.array((point[i_along], point[i_across])) - side.p
    t = float(rel @ side.d)
    return (_clamp((side.length - t) / side.length),
            _clamp((float(point[i_up]) - ground) / top))


def _clamp(value: float) -> float:
    return min(max(value, 0.0), 1.0)


def _plain(triangle: numpy.ndarray) -> _Face:
    return _Face([tuple(point) for point in triangle], None, PLAIN)


def _material(index: int) -> str:
    return f"wall_{index:02d}"


def _write_obj(path: Path, faces: list[_Face]) -> None:
    """OBJ без общих вершин: у каждой грани свои v/vt — UV не зависят от соседей."""
    vertices: list[tuple[float, float, float]] = []
    uvs: list[tuple[float, float]] = []
    lines = ["# genfacade: фасады на 3D-модель (gf#393)", f"mtllib {MTL_NAME}"]
    records = []
    for face in faces:
        start = len(vertices)
        vertices += face.vertices
        if face.uvs is not None:
            start_uv = len(uvs)
            uvs += face.uvs
            records.append((face.material, start, start_uv, len(face.vertices)))
        else:
            records.append((face.material, start, None, len(face.vertices)))
    lines += [f"v {x:.6f} {y:.6f} {z:.6f}" for x, y, z in vertices]
    lines += [f"vt {u:.6f} {v:.6f}" for u, v in uvs]
    material = None
    for name, start, start_uv, count in records:
        if name != material:
            lines.append(f"usemtl {name}")
            material = name
        if start_uv is None:
            lines.append("f " + " ".join(str(start + i + 1) for i in range(count)))
        else:
            lines.append("f " + " ".join(f"{start + i + 1}/{start_uv + i + 1}"
                                         for i in range(count)))
    path.write_text("\n".join(lines) + "\n")


def _write_mtl(path: Path, textures: list[Path], cfg: Config) -> None:
    """Материалы: стена — своя текстура, остальные грани — цвет `library.fill.other`."""
    lines = []
    for k, png in enumerate(textures):
        lines += [f"newmtl {_material(k)}", "Kd 1.000 1.000 1.000",
                  f"map_Kd {png.name}", ""]
    lines += [f"newmtl {PLAIN}", f"Kd {_kd(cfg.library.fill.other)}", ""]
    path.write_text("\n".join(lines))


def _kd(color: str) -> str:
    """Цвет `#rrggbb` → три канала Kd 0..1."""
    return " ".join(f"{int(color[i:i + 2], 16) / 255:.3f}" for i in (1, 3, 5))
