"""Ручные примеры для проверки форматов ответа шага 1, gf#855."""

from genfacade.models._step1_base import Action, ActionKind, Target
from genfacade.models.step1_schema import (
    DoorKind,
    MaterialPatch,
    PorchPatch,
    Step1Patch,
    Step1Response,
    WallOp,
    WallOpKind,
)
from genfacade.schema import (
    ColumnStyle,
    DeckMaterial,
    PaletteRole,
    PorchKind,
    RailingStyle,
    RoofKind,
    WallDecorKind,
    WindowGrid,
)


def _house() -> dict[str, Step1Response]:
    return {
        "classic": Step1Response(
            patch=Step1Patch(floors=1, roof_kind=RoofKind.HIP, style="classic"),
            reply="Одноэтажный дом в классическом стиле с вальмовой крышей."),
        "flat": Step1Response(
            patch=Step1Patch(floors=2, wing_floors=1, roof_kind=RoofKind.FLAT,
                             roof_pitch_deg=0.0, style="modern", environment="modern_gravel"),
            reply="Два этажа, одноэтажное крыло и плоская крыша. Вокруг дома гравий."),
        "slope": Step1Response(
            patch=Step1Patch(roof_kind=RoofKind.GABLE, roof_pitch_deg=37.5,
                             gable_over_entrance=True),
            reply="Двускатная крыша с уклоном 37,5° и щипцом над входом."),
        "trim": Step1Response(
            patch=Step1Patch(door_kind=DoorKind.PLAIN, casing=True, shutters=False,
                             canopy="flat", wall_decor=WallDecorKind.NONE),
            reply="Гладкая дверь, плоский козырёк, наличники без ставен. Стены без декора."),
        "grid": Step1Response(
            patch=Step1Patch(front_symmetry=False, glazing_density=0.0,
                             window_grid=WindowGrid.NONE),
            reply="Без симметрии фасада и переплётов. Целевая доля остекления 0%."),
        "on": Step1Response(
            patch=Step1Patch(gutters=True, chimneys=1), reply="Добавить водостоки и одну трубу."),
        "clear": Step1Response(
            patch=Step1Patch(gutters=False, chimneys=0), reply="Убрать водостоки и все трубы."),
    }


def _details() -> dict[str, Step1Response]:
    return {
        "windows": Step1Response(
            patch=Step1Patch(skylights=6, dormers=4),
            reply="Шесть мансардных окон на скат и четыре слуховых окна."),
        "clear_windows": Step1Response(
            patch=Step1Patch(skylights=0, dormers=0),
            reply="Убрать мансардные и слуховые окна."),
        "covering": Step1Response(
            patch=Step1Patch(materials={PaletteRole.ROOF: MaterialPatch(kind="profiled_sheet")}),
            reply="Заменить кровельное покрытие на профнастил, сохранить цвет."),
        "color": Step1Response(
            patch=Step1Patch(materials={PaletteRole.MAIN: MaterialPatch(color="#f4eedf")}),
            reply="Для основной отделки стен использовать цвет #f4eedf."),
        "palette": Step1Response(
            patch=Step1Patch(materials={
                PaletteRole.MAIN: MaterialPatch(kind="brick", color="#be463b"),
                PaletteRole.ROOF: MaterialPatch(kind="metal_tile", color="#252e37"),
            }, vivid_palette=True, accent_trim="#ffee33", door_color="#e81b30"),
            reply="Яркая палитра. Красный кирпич, тёмная металлочерепица и жёлтая отделка."),
        "porch": Step1Response(
            patch=Step1Patch(porch_roof=PorchPatch(
                enabled=True, roof_kind=PorchKind.MAIN, columns=ColumnStyle.TIMBER,
                railings=RailingStyle.CROSS, deck=DeckMaterial.WOOD)),
            reply="Продлить крышу над террасой с деревянным настилом, столбами и крестовинами."),
        "porch_off": Step1Response(
            patch=Step1Patch(porch_roof=PorchPatch(enabled=False)),
            reply="Убрать навес террасы."),
    }


def _operations() -> dict[str, Step1Response]:
    return {
        "refusal": Step1Response(
            unsupported=["бассейн"],
            reply="Бассейн не поддерживается.\nФасады остались без изменений."),
        "walls": Step1Response(
            wall_ops=[WallOp(kind=WallOpKind.MAKE_BLIND, side="N"),
                      WallOp(kind=WallOpKind.MAKE_PANORAMIC, side="S")],
            reply="Убрать окна с севера, на юге сделать остекление панорамным."),
        "copy": Step1Response(
            action=Action(op=ActionKind.COPY, target=Target.DOOR, source=Target.ROOF),
            reply="Перенести цвет кровли на дверь."),
        "address": Step1Response(
            action=Action(op=ActionKind.WIDER, target=Target.WINDOW, side="S",
                          floor=1, number=2, amount_cm=5),
            reply="Расширить на 5 см второе окно слева на южном фасаде первого этажа."),
    }


def examples() -> dict[str, dict]:
    """Полные ответы как в CorpusRecord.to_chat_example, включая пустые коллекции."""
    records = _house() | _details() | _operations()
    return {key: answer.model_dump(mode="json", exclude_none=True)
            for key, answer in records.items()}
