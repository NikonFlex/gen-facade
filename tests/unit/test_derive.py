"""Выводимые элементы проёма (gf#212, `facade: Состав фасада по уровням`): модель ставит у проёма
признак, прямоугольник подоконника, наличника, ставен и козырька считает код (derive.py)."""

import pytest

from genfacade import derive, guidelines
from genfacade.datasets.synthetic import build
from genfacade.schema import (
    EPS,
    Element,
    ElementClass,
    FixedField,
    GuidelineCheck,
    Mode,
    Opening,
    OpeningKind,
    Trim,
)
from genfacade.snap import snap, snap_side
from genfacade.train import tokens

SEEDS = range(40)


@pytest.fixture(scope="module")
def answers(cfg):
    """Синтетические дома как ответ модели: записаны токенами и разобраны (оба режима)."""
    out = []
    for seed in SEEDS:
        sheet = build.sample(seed, cfg).sheet
        for mode in Mode:
            answer = tokens.answer(sheet, mode, cfg)
            out.append((answer, tokens.decode(answer, tokens.bare(sheet), cfg)))
    return out


def _children(f, parent: Element, cls: ElementClass) -> list[Element]:
    return [e for e in f.elements if e.cls is cls and e.parent == parent.id]


def _of(f, cls: ElementClass) -> list[Element]:
    return [e for e in f.elements if e.cls is cls]


@pytest.mark.slow
def test_sill_under_window_wider_by_overhang(answers, cfg):
    """У каждого окна с признаком подоконника — подоконник под ним: верх — низ окна, по ширине —
    окно плюс свес вида дома с каждой стороны."""
    sills = 0
    for answer, sheet in answers:
        look = cfg.derive.sill.get(sheet.spec.trim.sill)
        for f in sheet.facades:
            for w in _of(f, ElementClass.WINDOW):
                for s in _children(f, w, ElementClass.SILL):
                    assert s.y_m + s.h_m == pytest.approx(w.y_m)
                    assert s.x_m == pytest.approx(w.x_m - look.overhang_m)
                    assert s.w_m == pytest.approx(w.w_m + 2 * look.overhang_m)
                    assert s.h_m == pytest.approx(look.height_m)
                    sills += 1
        # подоконник — у каждого окна с признаком, а не только там, где он вывелся
        assert answer.count(tokens.tok(Trim.SILL)) == sum(
            len(_of(f, ElementClass.SILL)) for f in sheet.facades)
    assert sills > 0


def test_canopy_over_door(answers, cfg):
    """У двери с признаком козырька — козырёк над ней: шире двери на свес с каждой стороны (в
    пределах стены), от верха двери — зазор вида дома, не выше карниза."""
    canopies = 0
    for answer, sheet in answers:
        for f in sheet.facades:
            for d in _of(f, ElementClass.DOOR):
                for k in _children(f, d, ElementClass.CANOPY):
                    look = cfg.derive.canopy[sheet.spec.trim.canopy]
                    assert k.y_m == pytest.approx(d.y_m + d.h_m + look.gap_m)
                    assert k.x_m == pytest.approx(max(0.0, d.x_m - look.pad_m))
                    assert k.x_m + k.w_m == pytest.approx(
                        min(f.side.length_m, d.x_m + d.w_m + look.pad_m))
                    assert cfg.derive.canopy_min_h_m - EPS <= k.h_m <= look.height_m + EPS
                    assert k.y_m + k.h_m <= sheet.spec.eaves_m + EPS
                    canopies += 1
        assert answer.count(tokens.tok(Trim.CANOPY)) == sum(
            len(_of(f, ElementClass.CANOPY)) for f in sheet.facades)
    assert canopies > 0


def test_shutters_half_window_beside_frame(answers, cfg):
    """Ставни — пара по бокам окна шириной половину окна, высотой окна, вплотную к раме или
    наличнику, в пределах стены и не на соседнем проёме (shutter_width_us)."""
    pairs = 0
    for _, sheet in answers:
        for f in sheet.facades:
            for w in _of(f, ElementClass.WINDOW):
                blinds = sorted(_children(f, w, ElementClass.BLIND), key=lambda b: b.x_m)
                if not blinds:
                    continue
                casing = _children(f, w, ElementClass.MOLDING)
                off = w.x_m - casing[0].x_m if casing else 0.0
                left, right = blinds
                assert left.x_m + left.w_m == pytest.approx(w.x_m - off)
                assert right.x_m == pytest.approx(w.x_m + w.w_m + off)
                half = pytest.approx(cfg.derive.shutters[sheet.spec.trim.shutters].share * w.w_m)
                assert [b.w_m for b in blinds] == [half, half]
                assert all((b.y_m, b.h_m) == (w.y_m, w.h_m) for b in blinds)
                assert left.x_m >= -EPS and right.x_m + right.w_m <= f.side.length_m + EPS
                pairs += 1
    assert pairs > 0


@pytest.mark.slow
def test_house_has_no_more_window_sizes_than_types(cfg):
    """У синтетического дома окон разных размеров не больше window_types: ответ модели их
    передаёт без потерь."""
    for seed in SEEDS:
        sheet = build.sample(seed, cfg).sheet
        sizes = {(w.w_m, w.h_m) for f in sheet.facades for w in _of(f, ElementClass.WINDOW)}
        assert len(sizes) <= tokens.window_types(cfg), seed


def test_trims_follow_their_window_when_snapped(answers, cfg):
    """Привязка двигает окно — подоконник, наличник, ставни едут и тянутся с ним так же, как их
    поставил бы вывод (snap.py)."""
    def stacked(f) -> list[Element]:  # окна со ставнями, над или под которыми — окно на той же оси
        ws = _of(f, ElementClass.WINDOW)
        return [w for w in ws if _children(f, w, ElementClass.BLIND) and any(
            v is not w and abs(v.x_m - w.x_m) < EPS and v.w_m == w.w_m for v in ws)]

    sheet = next(s for _, s in answers if any(stacked(f) for f in s.facades))
    f = next(f for f in sheet.facades if stacked(f))
    w = stacked(f)[0]
    wall = derive.Wall(sheet.spec, f.side.length_m, cfg.derive)
    nudged = [e.model_copy(update={"x_m": e.x_m + 0.02, "w_m": e.w_m - 0.04, "fixed": []})
              if e.id == w.id else e for e in derive.base(f.elements)]
    moved = f.model_copy(update={"elements": derive.place(nudged, derive.flags(f.elements), wall)})
    idx = next(i for i, x in enumerate(sheet.facades) if x is f)
    facades = [moved if i == idx else x for i, x in enumerate(sheet.facades)]
    back = snap(sheet.model_copy(update={"facades": facades}), cfg.checks).facades[idx]
    snapped = next(e for e in back.elements if e.id == w.id)
    assert abs(snapped.x_m - (w.x_m + 0.02)) > EPS  # привязка окно сдвинула — к оси соседа
    again = derive.place(derive.base(back.elements), derive.flags(back.elements), wall)
    by_id = {e.id: e for e in again}
    for e in back.elements:
        assert (e.x_m, e.y_m, e.w_m, e.h_m) == pytest.approx(
            (by_id[e.id].x_m, by_id[e.id].y_m, by_id[e.id].w_m, by_id[e.id].h_m)), e.id


def test_frieze_counts_from_cornice_and_casing(cfg):
    """`window_head_to_eaves`: зазор — от верха окна с наличником до низа карниза. Окно с верхом
    на 0,4 м ниже отметки карниза под карнизом 0,25 м — прижато (0,15 < 0,2)."""
    rule = next(g for g in cfg.guidelines.guideline if g.check is GuidelineCheck.HEAD_TO_EAVES)
    # простой дом без частей: seed 0 стал домом со ступенью (gf#455), а у него лист из одной
    # стены не собирается
    sheet = next(s for s in (build.sample(seed, cfg).sheet for seed in SEEDS)
                 if not any(f.runs for f in s.facades))
    f = sheet.facades[0]
    top = sheet.spec.eaves_m - 0.4
    window = Element(id="w", cls=ElementClass.WINDOW, x_m=1.0, y_m=top - 1.3, w_m=1.0, h_m=1.3,
                     floor=sheet.spec.floors)
    cornice = Element(id="c", cls=ElementClass.CORNICE, x_m=0.0, y_m=sheet.spec.eaves_m - 0.25,
                      w_m=f.side.length_m, h_m=0.25)
    one = sheet.model_copy(update={"facades": [f.model_copy(update={
        "elements": [window, cornice]})]})
    assert guidelines.cases(rule, one, None) == [False]
    bare = sheet.model_copy(update={"facades": [f.model_copy(update={"elements": [window]})]})
    assert guidelines.cases(rule, bare, None) == [True]     # без карниза — до отметки, 0,4 м


@pytest.mark.slow
def test_synthetic_windows_keep_frieze(cfg):
    """Синтетика: у окна верхнего этажа до низа карниза — фриз из свода (gf#212: окна gf#211
    упирались в карниз)."""
    rule = next(g for g in cfg.guidelines.guideline if g.check is GuidelineCheck.HEAD_TO_EAVES)
    for seed in SEEDS:
        assert all(guidelines.cases(rule, build.sample(seed, cfg).sheet, None)), seed


def _with_canopy(cfg):
    """Параметры дома синтетики, у которого есть козырёк."""
    spec = build.sample(0, cfg).sheet.spec
    return spec.model_copy(update={"trim": spec.trim.model_copy(
        update={"canopy": "flat"})})


def test_trim_does_not_land_on_another_opening(cfg):
    """Выведенный элемент, который налез бы на чужой проём, не ставится (gf#242: козырёк двери
    на соседнем окне, ставни на соседних ставнях): у двери вплотную к окну козырька нет, у
    отдельной двери — есть."""
    spec = _with_canopy(cfg)
    door = Element(id="d", cls=ElementClass.DOOR, x_m=2.0, y_m=0.0, w_m=0.9, h_m=2.1, floor=1)
    window = Element(id="w", cls=ElementClass.WINDOW, x_m=3.0, y_m=1.0, w_m=1.0, h_m=1.5, floor=1)
    wall, marks = derive.Wall(spec, 8.0, cfg.derive), {"d": {Trim.CANOPY}}
    near = derive.place([door, window], marks, wall)
    far = derive.place([door, window.model_copy(update={"x_m": 5.0})], marks, wall)
    canopies = [[e for e in got if e.cls is ElementClass.CANOPY] for got in (near, far)]
    assert [len(c) for c in canopies] == [0, 1]


def test_door_beyond_the_wall_gets_no_canopy(cfg):
    """Дверь за краем стены (GPU run 41542203924, датчик обучения gf#217: козырёк шириной −6,9 м
    ронял обучение): козырька нет, дверь остаётся — её бракует валидатор."""
    spec = _with_canopy(cfg)
    door = Element(id="d", cls=ElementClass.DOOR, x_m=15.0, y_m=0.0, w_m=0.9, h_m=2.1, floor=1)
    got = derive.place([door], {"d": {Trim.CANOPY}}, derive.Wall(spec, 8.0, cfg.derive))
    assert [e.id for e in got] == ["d"]


def test_child_of_narrowed_opening_keeps_positive_width(cfg):
    """Окно плана намного уже окна модели (сайдлайт 0,37 м, ffh-southern, gf#257): крыльцо
    модели на этом окне сужается в долю проёма и остаётся внутри него, а не уходит в минус."""
    f = build.sample(0, cfg).sheet.facades[0]
    side = f.side.model_copy(update={"openings": [
        Opening(kind=OpeningKind.WINDOW, x_m=5.47, width_m=0.37)]})
    window = Element(id="w", cls=ElementClass.WINDOW, x_m=5.0, y_m=1.0, w_m=0.95, h_m=1.25,
                     floor=1, fixed=[FixedField.X, FixedField.W])
    porch = Element(id="p", cls=ElementClass.PORCH, x_m=5.2, y_m=0.0, w_m=0.4, h_m=0.6, floor=1,
                    parent="w")
    got = snap_side(f.model_copy(update={"side": side, "elements": [window, porch]}), cfg.checks)
    snapped = {e.id: e for e in got.elements}
    assert (snapped["w"].x_m, snapped["w"].w_m) == pytest.approx((5.47, 0.37))
    assert snapped["p"].w_m > EPS
    assert 5.47 - EPS <= snapped["p"].x_m <= snapped["p"].x_m + snapped["p"].w_m <= 5.84 + EPS


def test_casing_applies_uniformly_to_non_panoramic_windows(cfg):
    """gf#587: при `spec.trim.casing != none` наличники ставятся на все обычные окна стены,
    даже если модель выдала признак `Trim.CASING` только части окон; панорамное окно без
    признака остаётся без наличника, а при `casing == none` наличников нет нигде."""
    from genfacade.schema import OpeningVariant, VariantKind

    spec_on = build.sample(0, cfg).sheet.spec
    spec_on = spec_on.model_copy(update={"trim": spec_on.trim.model_copy(
        update={"casing": "flat", "shutters": "none"})})
    w1 = Element(id="w1", cls=ElementClass.WINDOW, x_m=1.0, y_m=1.0, w_m=1.0, h_m=1.4, floor=1)
    w2 = Element(id="w2", cls=ElementClass.WINDOW, x_m=3.5, y_m=1.0, w_m=1.0, h_m=1.4, floor=1)
    wp = Element(id="wp", cls=ElementClass.WINDOW, x_m=6.0, y_m=0.0, w_m=1.6, h_m=2.1, floor=1,
                 variant=OpeningVariant(kind=VariantKind.PANORAMIC))
    got = derive.place([w1, w2, wp], {"w1": {Trim.CASING}}, derive.Wall(spec_on, 9.0, cfg.derive))
    parents = {e.parent for e in got if e.cls is ElementClass.MOLDING}
    assert parents == {"w1", "w2"}

    spec_off = spec_on.model_copy(update={"trim": spec_on.trim.model_copy(
        update={"casing": "none"})})
    got_off = derive.place([w1, w2, wp], {"w1": {Trim.CASING}},
                           derive.Wall(spec_off, 9.0, cfg.derive))
    assert not any(e.cls is ElementClass.MOLDING for e in got_off)
