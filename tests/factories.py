"""Минимальные согласованные объекты. Поля конкретного сценария задаёт тест."""

from polyfactory.factories.pydantic_factory import ModelFactory

from genfacade.models.step1_schema import Step1Response
from genfacade.schema import (
    BuildingType,
    FacadeSheet,
    HouseSpec,
    Roof,
    RoofKind,
    Side,
    SideFacade,
)


class HouseSpecFactory(ModelFactory[HouseSpec]):
    __use_defaults__ = True
    building_type = BuildingType.COTTAGE
    floors = 1
    floor_heights_m = [3.0]
    plinth_m = 0.4
    eaves_m = 3.4
    roof = Roof(kind=RoofKind.GABLE, pitch_deg=30)
    materials = []


class SideFacadeFactory(ModelFactory[SideFacade]):
    __use_defaults__ = True
    side = Side(index=0, length_m=10, orientation=(0, -1))


class FacadeSheetFactory(ModelFactory[FacadeSheet]):
    __use_defaults__ = True
    spec = HouseSpecFactory

    @classmethod
    def facades(cls) -> list[SideFacade]:
        return [SideFacadeFactory.build()]


class Step1ResponseFactory(ModelFactory[Step1Response]):
    __use_defaults__ = True
    reply = "Готово."
