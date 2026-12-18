"""Pydantic-схемы ответов API вкладки «Датасеты» в GenFacade Lab (gf#741)."""

from enum import StrEnum

from pydantic import BaseModel

from genfacade.schema import HouseSpec
from genfacade.viewer.responses import PartialSpec


class DatasetSource(StrEnum):
    """Источники корпуса датасетов в Lab."""

    MANUAL = "manual"
    SYNTHETIC = "synthetic"
    BUILDINGNET = "buildingnet"
    RESPLAN = "resplan"
    E2E = "e2e"


class FacadeBenchBadge(StrEnum):
    """Краткий статус проверки FacadeBench на карточке дома."""

    PASS = "pass"  # noqa: S105 — статус проверки FacadeBench, не пароль
    FAIL = "fail"
    PENDING = "pending"
    NA = "na"


class OriginBreakdown(BaseModel):
    """Разбивка источника manual по происхождению разметки."""

    name: str
    train: int
    val: int
    test: int
    total: int


class DatasetSourceSummary(BaseModel):
    """Строка паспорта одного источника корпуса."""

    id: DatasetSource
    title: str
    role: str
    total: int
    train: int
    val: int
    test: int
    on_disk: bool
    disk_count: int
    note: str
    origins: list[OriginBreakdown] = []


class Dev82Summary(BaseModel):
    """Сводка рабочего набора dev82-v2."""

    edition: str
    total: int
    train: int
    val: int
    clean: int
    failed: int


class DistributionBin(BaseModel):
    """Один столбец распределения в шапке вкладки «Датасеты»."""

    value: str
    label: str
    count: int
    share: float


class CorpusDistributions(BaseModel):
    """Распределения признаков по доступным домам корпуса."""

    sample_size: int
    floors: list[DistributionBin]
    roofs: list[DistributionBin]
    stepped: list[DistributionBin]
    origins: list[DistributionBin]


class SyntheticProfileSummary(BaseModel):
    """Паспортная сводка профиля генерации синтетики (synthetic_profile.py)."""

    styles_count: int
    roof_kinds: list[str]
    contour_weights: list[DistributionBin]


class DatasetOverviewResponse(BaseModel):
    """Верхняя сводка корпуса: паспорт, dev82, распределения и профиль синтетики."""

    total_houses: int
    sources: list[DatasetSourceSummary]
    dev82: Dev82Summary
    distributions: CorpusDistributions
    synthetic_profile: SyntheticProfileSummary


class DatasetItemCard(BaseModel):
    """Карточка одного дома/плана в едином браузере датасетов."""

    id: str
    source: DatasetSource
    origin: str
    split: str
    dev82: bool
    dev82_clean: bool | None = None
    floors: int | None = None
    roof: str = ""
    stepped: bool = False
    style: str = ""
    openings: int | None = None
    facadebench_status: FacadeBenchBadge
    preview_url: str | None = None
    detail_url: str


class DatasetFacets(BaseModel):
    """Доступные значения фильтров для текущего среза."""

    floors: list[int]
    roofs: list[str]
    splits: list[str]


class DatasetBrowserResponse(BaseModel):
    """Страница единого браузера датасетов с фильтрами и пагинацией."""

    source: str
    total: int
    offset: int
    limit: int
    source_on_disk: bool
    source_notice: str
    facets: DatasetFacets
    items: list[DatasetItemCard]


class SourceImageInfo(BaseModel):
    """Исходное фото/чертёж проекта на диске."""

    name: str
    kind: str
    url: str


class Dev82Row(BaseModel):
    """Строка проверки дома в dev82-v2.csv."""

    split: str
    clean: bool
    seams: int
    unmatched: int
    with_openings_iou: float | None = None
    blind_iou: float | None = None
    errors: str = ""


class FacadeBenchDetail(BaseModel):
    """Подробный статус FacadeBench 0.2.1 для выбранного дома."""

    status: str
    profile: str
    checks_total: int
    checks_failed: int
    failed_checks: list[str]
    note: str = ""


class DatasetItemDetail(BaseModel):
    """Полная карточка просмотра дома (4 режима: 2D SVG, 3D, план, исходники)."""

    item: DatasetItemCard
    sheet_svg_url: str | None = None
    plan_svg_url: str | None = None
    house3d_url: str | None = None
    spec: HouseSpec | PartialSpec | None = None
    facadebench: FacadeBenchDetail
    raw_format: str
    raw_text: str
    source_images: list[SourceImageInfo] = []
    prompt: str | None = None
    dev82_info: Dev82Row | None = None
