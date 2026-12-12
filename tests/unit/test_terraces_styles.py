"""Стилевые террасы (gf#539): четыре вида колонн, четыре вида перил и настил — в схеме, 2D и 3D.

Умолчания стилей — `config/styles.toml`; выбор у навеса — поля `PorchRoof` (нет — стиль дома).
Старые файлы разметки без полей читаются как раньше. Стаб шага 1 ставит террасу по слову текста.
"""

from test_porch_roofs import CFG, terrace

from genfacade import porch_roofs
from genfacade.models import stub
from genfacade.render.house3d import house_3d
from genfacade.render.svg import sheet_svg
from genfacade.schema import (
    ColumnStyle,
    DeckMaterial,
    FacadeSheet,
    PorchKind,
    PorchRoof,
    RailingStyle,
)

STYLES = sorted(CFG.styles.styles)


def styled(name: str, **mark) -> FacadeSheet:
    """Дом разметки с одной террасой на стороне входа в стиле `name`."""
    sheet = terrace(**mark)
    return sheet.model_copy(update={
        "spec": sheet.spec.model_copy(update={"style": name})})


def awning(sheet: FacadeSheet) -> porch_roofs.Awning:
    (found,) = porch_roofs.find(sheet, CFG)
    return found


def classes(sheet: FacadeSheet) -> set[str]:
    """CSS-классы кусков террасы на листе."""
    svg = sheet_svg(sheet, CFG)
    return {word.split('"')[0] for word in svg.split('class="porch-')[1:]}


def test_every_style_has_a_terrace_look():
    """Все 12 стилей называют вид колонн, перил, настила и кровли навеса — без умолчаний кода."""
    assert len(STYLES) == 12
    for name in STYLES:
        rule = CFG.styles.styles[name]
        assert isinstance(rule.column_style, ColumnStyle)
        assert isinstance(rule.railing_style, RailingStyle)
        assert isinstance(rule.deck_material, DeckMaterial)
        assert isinstance(rule.porch_roof_kind, PorchKind)
    assert CFG.styles.styles["classic"].column_style is ColumnStyle.CLASSIC
    assert CFG.styles.styles["chalet"].column_style is ColumnStyle.TIMBER
    assert CFG.styles.styles["craftsman"].column_style is ColumnStyle.CRAFTSMAN
    assert CFG.styles.styles["modern"].column_style is ColumnStyle.STEEL
    assert CFG.styles.styles["modern"].railing_style is RailingStyle.GLASS
    assert CFG.styles.styles["scandinavian"].railing_style is RailingStyle.VERTICAL
    assert CFG.styles.styles["classic"].deck_material is DeckMaterial.STONE
    assert CFG.styles.styles["chalet"].deck_material is DeckMaterial.WOOD


def test_old_markup_reads_without_terrace_fields():
    """Старый файл разметки без вида террасы читается: поля пусты, а вид берётся из стиля."""
    raw = PorchRoof(side=0, x_m=(0.0, 3.0), depth_m=2.4, bottom_m=2.0, top_m=2.6,
                    kind=PorchKind.SHED, posts=2).model_dump(mode="json")
    for field in ("column_style", "railing_style", "deck_material"):
        raw.pop(field)
    old = PorchRoof.model_validate(raw)
    assert (old.column_style, old.railing_style, old.deck_material) == (None, None, None)
    assert awning(styled("classic")).column is ColumnStyle.CLASSIC


def test_explicit_porch_style_beats_the_house_style():
    """Вид, заданный у навеса, важнее стиля дома."""
    sheet = styled("classic")
    spec = sheet.spec.model_copy(update={"porch_roofs": [
        sheet.spec.porch_roofs[0].model_copy(update={
            "column_style": ColumnStyle.STEEL,
            "railing_style": RailingStyle.GLASS,
            "deck_material": DeckMaterial.CONCRETE})]})
    found = awning(sheet.model_copy(update={"spec": spec}))
    assert (found.column, found.railing, found.deck) == (
        ColumnStyle.STEEL, RailingStyle.GLASS, DeckMaterial.CONCRETE)


def test_four_column_styles_draw_differently_in_2d():
    """Колонны четырёх видов дают разные куски на листе: светлая, брус с подкосами, камень
    постамента, металл."""
    classic = classes(styled("classic"))
    timber = classes(styled("chalet"))
    craftsman = classes(styled("craftsman"))
    steel = classes(styled("modern"))
    assert "post-light" in classic and "metal" not in classic
    assert "post" in timber and "post-brace" in timber
    assert "post-stone" in craftsman
    assert "metal" in steel and "post" not in steel
    assert len(classic & timber) < len(classic | timber)


def test_four_railing_styles_draw_differently_in_2d():
    """Перила четырёх видов: у стекла экран, у остальных — ригели с заполнением; рейки чаще
    балясин и крестовин."""
    counts = {}
    for name, style in (("classic", RailingStyle.BALUSTERS), ("chalet", RailingStyle.CROSS),
                        ("scandinavian", RailingStyle.VERTICAL), ("modern", RailingStyle.GLASS)):
        ruled = awning(styled(name, railing=True))
        assert ruled.railing is style
        counts[style] = sum(1 for m in ruled.rails if m.part is porch_roofs.Part.RAIL)
        if style is RailingStyle.GLASS:
            assert any(m.part is porch_roofs.Part.RAIL_PANE for m in ruled.rails)
            assert "rail-pane" in classes(styled(name, railing=True))
    assert counts[RailingStyle.VERTICAL] > counts[RailingStyle.BALUSTERS] > 0


def test_terrace_3d_carries_columns_rails_and_deck_material():
    """3D получает куски колонн и перил по стилю и вид настила для текстуры."""
    items = house_3d(styled("classic", railing=True), CFG)["items"]
    parts = {m["part"] for m in items["columns"]}
    assert porch_roofs.Part.POST_LIGHT in parts
    assert {r["part"] for r in items["rails"]} >= {porch_roofs.Part.RAIL}
    assert {d["kind"] for d in items["decks"]} == {DeckMaterial.STONE}
    glass = house_3d(styled("modern", railing=True), CFG)["items"]
    assert any(m["part"] is porch_roofs.Part.METAL for m in glass["columns"])
    assert any(r["part"] is porch_roofs.Part.RAIL_PANE for r in glass["rails"])
    assert {d["kind"] for d in glass["decks"]} == {DeckMaterial.CONCRETE}


def test_stub_puts_a_terrace_on_the_entrance_side():
    """Шаг 1: «терраса» в описании — крытая терраса на стороне входа, с перилами и столбами;
    без слова её нет, «без террасы» убирает."""
    rules = CFG.models.spec
    spec = stub.spec_model("A cosy house with a terrace", rules)
    (given,) = spec.porch_roofs
    assert given.side == 0 and given.railing and given.posts >= 2
    assert given.depth_m == stub.TERRACE_DEPTH_M
    assert given.column_style is None and given.railing_style is None
    assert stub.spec_model("A cosy house", rules).porch_roofs == []
    assert stub.spec_model("Дом без террасы", rules).porch_roofs == []
