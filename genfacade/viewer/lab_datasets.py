"""Серверная логика и маршруты вкладки «Датасеты» в GenFacade Lab (gf#741).

Покрывает весь корпус проекта:
- Manual (146 домов из `splits/manual_manifest.json` + `markup/` + `docs/data/dev82-v2.csv`);
- Synthetic (9 996 домов: 9 492 train / 504 val + профиль `synthetic`);
- BuildingNet (618 домов: 498 train / 53 val / 67 test);
- ResPlan (локальные планы) и e2e-pilot (17 пар «план + текст» из `tools/e2e_pilot_cases.toml`).

Если часть `data/` отсутствует на диске (например, в CI), маршруты отдают паспортные сводки
и аккуратный флаг `source_on_disk=False` без падений.
"""

import csv
import json
import tomllib
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response

from genfacade import pipeline
from genfacade.config import Config
from genfacade.datasets import manual, store
from genfacade.models import stub
from genfacade.plan.genplan_svg import PlanError
from genfacade.plan.preprocess import preprocess
from genfacade.render import house3d, plan_svg, svg
from genfacade.schema import (
    ElementClass,
    FacadeSheet,
    Mode,
    Plan,
    Refusal,
    Sample,
    Source,
    Split,
    refusal_record,
)
from genfacade.viewer.house_response import House3dResponse
from genfacade.viewer.lab_datasets_responses import (
    CorpusDistributions,
    DatasetBrowserResponse,
    DatasetFacets,
    DatasetItemCard,
    DatasetItemDetail,
    DatasetOverviewResponse,
    DatasetSource,
    DatasetSourceSummary,
    Dev82Row,
    Dev82Summary,
    DistributionBin,
    FacadeBenchBadge,
    FacadeBenchDetail,
    OriginBreakdown,
    SourceImageInfo,
    SyntheticProfileSummary,
)

_REPO_ROOT = Path(__file__).resolve().parents[2]
_RAW_LIMIT = 40_000
_OPENING_NAMES = frozenset({
    ElementClass.WINDOW.value,
    ElementClass.DOOR.value,
    ElementClass.GARAGE_DOOR.value,
})
_PASSPORT_COUNTS: dict[DatasetSource, tuple[int, int, int, int]] = {
    DatasetSource.MANUAL: (146, 67, 15, 64),
    DatasetSource.SYNTHETIC: (9996, 9492, 504, 0),
    DatasetSource.BUILDINGNET: (618, 498, 53, 67),
    DatasetSource.RESPLAN: (89, 0, 0, 89),
    DatasetSource.E2E: (17, 0, 0, 17),
}
_SOURCE_META: dict[DatasetSource, tuple[str, str, str]] = {
    DatasetSource.MANUAL: (
        "Manual (ручная разметка)",
        "Эталонный тест и dev82",
        "stroim 97 (67/15/15) · freefarmhouse 27 · solar-decathlon 22",
    ),
    DatasetSource.SYNTHETIC: (
        "Synthetic",
        "Основной корпус обучения шага 4",
        "Профиль генерации synthetic_profile.py",
    ),
    DatasetSource.BUILDINGNET: (
        "BuildingNet",
        "Дообучение на реальных 3D-коттеджах",
        "Официальные сплиты BuildingNet v1",
    ),
    DatasetSource.RESPLAN: (
        "ResPlan",
        "Независимые векторные планы этажей",
        "Вспомогательный набор для проверки сходимости",
    ),
    DatasetSource.E2E: (
        "e2e-pilot",
        "Сквозной пилот «план + текст»",
        "17 независимых пар из tools/e2e_pilot_cases.toml",
    ),
}
_DEV82_FILTER = "dev82"
_STEPPED_MAP: dict[str, bool] = {"yes": True, "no": False}
_manual_cards_cache: dict[tuple[str, int], list[DatasetItemCard]] = {}
_manual_sample_cache: dict[str, Sample] = {}
_e2e_bundle_cache: dict[str, tuple[Plan, FacadeSheet]] = {}
_fb_cache: dict[str, FacadeBenchDetail] = {}


@dataclass(frozen=True)
class _FilterQuery:
    source: str
    split: str
    floors: int | None
    roof: str
    stepped: str
    facadebench: str
    q: str
    offset: int
    limit: int


def register(app: FastAPI, cfg: Config) -> None:
    """Подключить маршруты `/api/lab/datasets/*` к FastAPI-приложению."""
    _register_overview_and_list(app, cfg)
    _register_item_routes(app, cfg)


def _register_overview_and_list(app: FastAPI, cfg: Config) -> None:
    @app.get(
        "/api/lab/datasets/overview",
        response_model=DatasetOverviewResponse,
        response_model_exclude_unset=True,
    )
    def datasets_overview() -> DatasetOverviewResponse:
        return _build_overview(cfg)

    @app.get(
        "/api/lab/datasets/items",
        response_model=DatasetBrowserResponse,
        response_model_exclude_unset=True,
    )
    def datasets_items(
        source: str = "",
        split: str = "",
        floors: int | None = None,
        roof: str = "",
        stepped: str = "",
        facadebench: str = "",
        q: str = "",
        offset: int = 0,
        limit: int = 24,
    ) -> DatasetBrowserResponse:
        query = _FilterQuery(
            source=source.strip().lower(),
            split=split.strip().lower(),
            floors=floors,
            roof=roof.strip().lower(),
            stepped=stepped.strip().lower(),
            facadebench=facadebench.strip().lower(),
            q=q.strip().lower(),
            offset=max(0, offset),
            limit=max(1, min(limit, 100)),
        )
        return _list_items(cfg, query)


def _register_item_routes(app: FastAPI, cfg: Config) -> None:
    @app.get(
        "/api/lab/datasets/item/{source}/{item_id}",
        response_model=DatasetItemDetail,
        response_model_exclude_unset=True,
    )
    def dataset_item_detail(source: str, item_id: str) -> DatasetItemDetail:
        return _build_item_detail(cfg, _parse_source(source), _check_id(item_id))

    @app.get("/api/lab/datasets/item/{source}/{item_id}/sheet.svg", response_class=Response)
    def dataset_item_sheet(source: str, item_id: str) -> Response:
        sheet = _load_sheet(cfg, _parse_source(source), _check_id(item_id))
        return Response(svg.sheet_svg(sheet, cfg), media_type="image/svg+xml")

    @app.get("/api/lab/datasets/item/{source}/{item_id}/plan.svg", response_class=Response)
    def dataset_item_plan(source: str, item_id: str) -> Response:
        svg_text = _load_plan_svg(cfg, _parse_source(source), _check_id(item_id))
        return Response(svg_text, media_type="image/svg+xml")

    @app.get(
        "/api/lab/datasets/item/{source}/{item_id}/house3d",
        response_model=House3dResponse,
        response_model_exclude_unset=True,
    )
    def dataset_item_3d(source: str, item_id: str) -> dict[str, object]:
        sheet = _load_sheet(cfg, _parse_source(source), _check_id(item_id))
        return house3d.house_3d(sheet, cfg)


def _parse_source(raw: str) -> DatasetSource:
    try:
        return DatasetSource(raw)
    except ValueError as exc:
        raise HTTPException(404, refusal_record(Refusal.NO_SAMPLE, raw)) from exc


def _check_id(item_id: str) -> str:
    if not item_id or "/" in item_id or "\\" in item_id or ".." in item_id:
        raise HTTPException(400, refusal_record(Refusal.INVALID_REQUEST, item_id))
    return item_id


def _find_path(rel: str) -> Path:
    return next((b / rel for b in (Path.cwd(), _REPO_ROOT) if (b / rel).exists()), _REPO_ROOT / rel)


def _load_manifest_splits() -> dict[str, Split]:
    path = _find_path("splits/manual_manifest.json")
    if not path.is_file():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {k: Split(v["split"]) for k, v in raw["houses"].items()}


def _load_dev82() -> dict[str, Dev82Row]:
    path = _find_path("docs/data/dev82-v2.csv")
    if not path.is_file():
        return {}
    rows: dict[str, Dev82Row] = {}
    with path.open(encoding="utf-8", newline="") as stream:
        for rec in csv.DictReader(stream):
            errs = ", ".join(filter(None, [rec["with_openings_errors"], rec["blind_errors"]]))
            rows[rec["id"]] = Dev82Row(
                split=rec["split"],
                clean=rec["clean"] == "1" and not errs,
                seams=int(rec["seams"]),
                unmatched=int(rec["unmatched"]),
                with_openings_iou=_opt_float(rec["with_openings_iou"]),
                blind_iou=_opt_float(rec["blind_iou"]),
                errors=errs,
            )
    return rows


def _opt_float(val: str) -> float | None:
    return round(float(val), 4) if val else None


def _load_prompts() -> dict[str, str]:
    path = _find_path("markup/prompts.toml")
    if not path.is_file():
        return {}
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    return {k: str(v["text"]) for k, v in raw.get("prompts", {}).items()}


def _manual_toml_paths(cfg: Config) -> dict[str, tuple[str, Path]]:
    folder = cfg.data.manual.paths.markup_dir
    if not folder.is_dir():
        folder = _find_path("markup")
    out: dict[str, tuple[str, Path]] = {}
    if not folder.is_dir():
        return out
    for sub in sorted(p for p in folder.iterdir() if p.is_dir()):
        for toml_path in sorted(sub.glob("*.toml")):
            out[toml_path.stem] = (sub.name, toml_path)
    return out


def _is_stepped_toml(raw: dict) -> bool:
    sides = raw.get("sides", [])
    if len(sides) > 4 or raw.get("part_roofs"):
        return True
    return any(
        side.get("inner") or len(side.get("eaves", [])) > 1
        for side in sides
        if isinstance(side, dict)
    )


def _count_openings_toml(raw: dict) -> int:
    total = 0
    for side in raw.get("sides", []):
        if not isinstance(side, dict):
            continue
        for elem in side.get("elements", []):
            if isinstance(elem, dict) and elem.get("cls") in _OPENING_NAMES:
                total += 1
    return total


def _manual_card(
    item_id: str,
    origin: str,
    toml_path: Path,
    manifest: dict[str, Split],
    dev82_map: dict[str, Dev82Row],
) -> DatasetItemCard:
    raw = tomllib.loads(toml_path.read_text(encoding="utf-8"))
    split = manifest[item_id].value if item_id in manifest else Split.TEST.value
    d82 = dev82_map.get(item_id)
    badge = _manual_badge(item_id, d82)
    floors = len(raw.get("floor_heights", [])) or 1
    return DatasetItemCard(
        id=item_id,
        source=DatasetSource.MANUAL,
        origin=origin,
        split=split,
        dev82=d82 is not None,
        dev82_clean=d82.clean if d82 is not None else None,
        floors=floors,
        roof=str(raw.get("roof_kind", "gable")),
        stepped=_is_stepped_toml(raw),
        style=str(raw.get("style", "")),
        openings=_count_openings_toml(raw),
        facadebench_status=badge,
        preview_url=f"/api/lab/datasets/item/{DatasetSource.MANUAL.value}/{item_id}/sheet.svg",
        detail_url=f"/api/lab/datasets/item/{DatasetSource.MANUAL.value}/{item_id}",
    )


def _manual_badge(item_id: str, d82: Dev82Row | None) -> FacadeBenchBadge:
    cached = _fb_cache.get(f"{DatasetSource.MANUAL.value}:{item_id}")
    if cached is not None:
        return _status_to_badge(cached.status)
    if d82 is None:
        return FacadeBenchBadge.PENDING
    return FacadeBenchBadge.PASS if d82.clean else FacadeBenchBadge.FAIL


def _status_to_badge(status: str) -> FacadeBenchBadge:
    if status == "PASS":  # noqa: S105 — статус проверки FacadeBench, не пароль
        return FacadeBenchBadge.PASS
    if status == "FAIL":
        return FacadeBenchBadge.FAIL
    return FacadeBenchBadge.PENDING


def _manual_cards(cfg: Config) -> list[DatasetItemCard]:
    paths = _manual_toml_paths(cfg)
    folder = cfg.data.manual.paths.markup_dir
    key = (str(folder if folder.is_dir() else _find_path("markup")), len(paths))
    if key not in _manual_cards_cache:
        manifest = _load_manifest_splits()
        dev82_map = _load_dev82()
        _manual_cards_cache[key] = [
            _manual_card(item_id, origin, path, manifest, dev82_map)
            for item_id, (origin, path) in sorted(paths.items())
        ]
    return [
        c.model_copy(update={"facadebench_status": _cached_or(c)})
        for c in _manual_cards_cache[key]
    ]


def _cached_or(card: DatasetItemCard) -> FacadeBenchBadge:
    cached = _fb_cache.get(f"{card.source.value}:{card.id}")
    return _status_to_badge(cached.status) if cached is not None else card.facadebench_status


@lru_cache(maxsize=8)
def _disk_ids(root: Path, src: Source, revision: int) -> list[str]:
    return store.ids(root, src)


def _sample_ids(root: Path, src: Source) -> list[str]:
    folder = root / src
    if not folder.is_dir():
        return []
    return _disk_ids(root, src, folder.stat().st_mtime_ns)


def _sample_card(src: Source, raw: dict) -> DatasetItemCard:
    sheet = raw["sheet"]
    spec = sheet["spec"]
    facades = sheet["facades"]
    sid = raw["id"]
    base = f"/api/lab/datasets/item/{src.value}/{sid}"
    return DatasetItemCard(
        id=sid, source=DatasetSource(src.value), origin=src.value, split=raw["split"],
        dev82=False, floors=spec["floors"], roof=spec["roof"]["kind"],
        stepped=len(facades) > 4 or bool(sheet.get("wings")), style=spec.get("style") or "",
        openings=sum(e["cls"] in _OPENING_NAMES for f in facades for e in f["elements"]),
        facadebench_status=FacadeBenchBadge.PENDING,
        preview_url=f"{base}/sheet.svg", detail_url=base,
    )


@lru_cache(maxsize=12000)
def _read_card(path: Path, src: Source, revision: int) -> DatasetItemCard:
    return _sample_card(src, json.loads(path.read_bytes()))


def _sample_cards(cfg: Config, src: Source, page: slice = slice(None)) -> list[DatasetItemCard]:
    root = cfg.data.paths.samples_dir.resolve()
    out = []
    for sid in _sample_ids(root, src)[page]:
        path = store.path(root, src, sid)
        card = _read_card(path, src, path.stat().st_mtime_ns)
        badge = _cached_or(card)
        if badge != card.facadebench_status:
            card = card.model_copy(update={"facadebench_status": badge})
        out.append(card)
    return out


def _cached_badge(src: DatasetSource, item_id: str) -> FacadeBenchBadge:
    cached = _fb_cache.get(f"{src.value}:{item_id}")
    return _status_to_badge(cached.status) if cached is not None else FacadeBenchBadge.PENDING


def _e2e_cases() -> list[dict[str, str]]:
    path = _find_path("tools/e2e_pilot_cases.toml")
    if not path.is_file():
        return []
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    return [dict(c) for c in raw.get("cases", [])]


def _e2e_cards(cfg: Config) -> list[DatasetItemCard]:
    out: list[DatasetItemCard] = []
    for case in _e2e_cases():
        cid = case["id"]
        spec = stub.spec_model(case["prompt"], cfg.models.spec)
        out.append(
            DatasetItemCard(
                id=cid,
                source=DatasetSource.E2E,
                origin="e2e-pilot",
                split=Split.TEST.value,
                dev82=False,
                floors=spec.floors,
                roof=spec.roof.kind.value,
                stepped="ступен" in case.get("footprint", "").lower()
                or "пристройк" in case.get("footprint", "").lower(),
                style=spec.style or "",
                openings=None,
                facadebench_status=_cached_badge(DatasetSource.E2E, cid),
                preview_url=f"/api/lab/datasets/item/{DatasetSource.E2E.value}/{cid}/plan.svg",
                detail_url=f"/api/lab/datasets/item/{DatasetSource.E2E.value}/{cid}",
            )
        )
    return out


def _data_dir(cfg: Config, name: str) -> Path:
    sibling = cfg.data.paths.samples_dir.parent / name
    return sibling if sibling.is_dir() else _find_path(f"data/{name}")


def stroim_dir(cfg: Config) -> Path:
    return cfg.data.paths.stroim_dir or _data_dir(cfg, "stroim")


def _resplan_files(cfg: Config) -> dict[str, Path]:
    root = (cfg.data.paths.resplan_dir or _data_dir(cfg, "resplan")).resolve()
    found: dict[str, Path] = {}
    for folder in (root / "houses", root):
        for ext in ("*.json", "*.svg"):
            for path in folder.glob(ext):
                if not path.name.startswith("_"):
                    found.setdefault(path.stem, path)
    return found


def _resplan_svg_path(path: Path) -> Path | None:
    svg_file = path.with_suffix(".svg")
    for candidate in (svg_file, path.parent / "svg" / svg_file.name):
        if candidate.is_file():
            return candidate
    return None


@lru_cache(maxsize=2048)
def _resplan_metadata(path: Path, revision: int) -> tuple[str, bool]:
    raw = json.loads(path.read_bytes()) if path.suffix == ".json" else {}
    return raw.get("split", Split.TEST.value), bool(raw.get("plan"))


def _resplan_card(path: Path) -> DatasetItemCard:
    split, has_plan = _resplan_metadata(path, path.stat().st_mtime_ns)
    base = f"/api/lab/datasets/item/resplan/{path.stem}"
    return DatasetItemCard(
        id=path.stem, source=DatasetSource.RESPLAN, origin="resplan", split=split,
        dev82=False, facadebench_status=FacadeBenchBadge.NA, detail_url=base,
        preview_url=f"{base}/plan.svg" if has_plan or _resplan_svg_path(path) else None,
    )


def _resplan_file(cfg: Config, item_id: str) -> Path:
    path = _resplan_files(cfg).get(item_id)
    if path is None:
        raise HTTPException(404, refusal_record(Refusal.NO_SAMPLE, item_id))
    return path


def _cards_for_source(cfg: Config, src: DatasetSource) -> list[DatasetItemCard]:
    if src is DatasetSource.MANUAL:
        return _manual_cards(cfg)
    if src is DatasetSource.SYNTHETIC:
        return _sample_cards(cfg, Source.SYNTHETIC)
    if src is DatasetSource.BUILDINGNET:
        return _sample_cards(cfg, Source.BUILDINGNET)
    if src is DatasetSource.RESPLAN:
        return [_resplan_card(p) for _, p in sorted(_resplan_files(cfg).items())]
    return _e2e_cards(cfg)


def _manual_origins(cards: list[DatasetItemCard]) -> list[OriginBreakdown]:
    by_origin: dict[str, Counter[str]] = {}
    for card in cards:
        by_origin.setdefault(card.origin, Counter())[card.split] += 1
    out: list[OriginBreakdown] = []
    for name in ("stroim", "freefarmhouse", "solar-decathlon"):
        cnt = by_origin.get(name, Counter())
        tr, va, te = cnt[Split.TRAIN.value], cnt[Split.VAL.value], cnt[Split.TEST.value]
        out.append(OriginBreakdown(name=name, train=tr, val=va, test=te, total=tr + va + te))
    return out


def _source_summary(
    cfg: Config, src: DatasetSource, manual_cards: list[DatasetItemCard]
) -> DatasetSourceSummary:
    title, role, note = _SOURCE_META[src]
    p_total, p_train, p_val, p_test = _PASSPORT_COUNTS[src]
    if src is DatasetSource.MANUAL:
        disk_count = len(manual_cards)
        origins = _manual_origins(manual_cards)
    elif src is DatasetSource.SYNTHETIC:
        disk_count = len(store.ids(cfg.data.paths.samples_dir, Source.SYNTHETIC))
        origins = []
    elif src is DatasetSource.BUILDINGNET:
        disk_count = len(store.ids(cfg.data.paths.samples_dir, Source.BUILDINGNET))
        origins = []
    elif src is DatasetSource.RESPLAN:
        files = _resplan_files(cfg)
        disk_count = len(files)
        if files:
            splits = Counter(
                _resplan_metadata(path, path.stat().st_mtime_ns)[0] for path in files.values()
            )
            p_total = disk_count
            p_train, p_val, p_test = splits[Split.TRAIN], splits[Split.VAL], splits[Split.TEST]
        origins = []
    else:
        disk_count = len(_e2e_cases())
        origins = []
    return DatasetSourceSummary(
        id=src,
        title=title,
        role=role,
        total=max(p_total, disk_count),
        train=p_train,
        val=p_val,
        test=p_test,
        on_disk=disk_count > 0,
        disk_count=disk_count,
        note=note,
        origins=origins,
    )


def _bins(counter: Counter[str], labels: dict[str, str], total: int) -> list[DistributionBin]:
    denom = max(1, total)
    return [
        DistributionBin(
            value=val,
            label=labels.get(val, val),
            count=cnt,
            share=round(cnt / denom, 4),
        )
        for val, cnt in counter.most_common()
    ]


def _distributions(cfg: Config, cards: list[DatasetItemCard]) -> CorpusDistributions:
    roof_labels = {k.value: v for k, v in cfg.drawing.labels.roof.items()}
    floors_cnt: Counter[str] = Counter()
    roofs_cnt: Counter[str] = Counter()
    stepped_cnt: Counter[str] = Counter()
    origins_cnt: Counter[str] = Counter()
    for card in cards:
        if card.floors is not None:
            floors_cnt[str(card.floors)] += 1
        if card.roof:
            roofs_cnt[card.roof] += 1
        stepped_cnt["stepped" if card.stepped else "regular"] += 1
        origins_cnt[card.origin] += 1
    n = len(cards)
    floor_labels = {k: f"{k} эт." for k in floors_cnt}
    step_labels = {"regular": "Прямоугольный / ровный", "stepped": "Ступенчатый / сложный"}
    return CorpusDistributions(
        sample_size=n,
        floors=_bins(floors_cnt, floor_labels, n),
        roofs=_bins(roofs_cnt, roof_labels, n),
        stepped=_bins(stepped_cnt, step_labels, n),
        origins=_bins(origins_cnt, {}, n),
    )


def _synthetic_profile(cfg: Config) -> SyntheticProfileSummary:
    weights = cfg.synthetic.contours.weights
    total = sum(weights.values()) or 1.0
    shape_labels = dict(cfg.drawing.labels.shape)
    bins = [
        DistributionBin(
            value=k.value,
            label=shape_labels.get(k.value, k.value),
            count=round(v * 100),
            share=round(v / total, 4),
        )
        for k, v in sorted(weights.items(), key=lambda kv: -kv[1])
    ]
    roofs = sorted({r.value for s in cfg.styles.styles.values() for r in s.roof_weights})
    return SyntheticProfileSummary(
        styles_count=len(cfg.styles.styles),
        roof_kinds=roofs,
        contour_weights=bins,
    )


def _build_overview(cfg: Config) -> DatasetOverviewResponse:
    manual_cards = _manual_cards(cfg)
    sources = [_source_summary(cfg, src, manual_cards) for src in DatasetSource]
    dev82_map = _load_dev82()
    tr = sum(1 for r in dev82_map.values() if r.split == Split.TRAIN.value)
    va = sum(1 for r in dev82_map.values() if r.split == Split.VAL.value)
    clean = sum(1 for r in dev82_map.values() if r.clean)
    return DatasetOverviewResponse(
        total_houses=sum(s.total for s in sources),
        sources=sources,
        dev82=Dev82Summary(
            edition="dev82-v2",
            total=len(dev82_map),
            train=tr,
            val=va,
            clean=clean,
            failed=len(dev82_map) - clean,
        ),
        distributions=_distributions(cfg, manual_cards),
        synthetic_profile=_synthetic_profile(cfg),
    )


def _matches(card: DatasetItemCard, query: _FilterQuery) -> bool:
    if query.split == _DEV82_FILTER and not card.dev82:
        return False
    if query.split and query.split != _DEV82_FILTER and card.split != query.split:
        return False
    if query.floors is not None and card.floors != query.floors:
        return False
    if query.roof and card.roof != query.roof:
        return False
    want_stepped = _STEPPED_MAP.get(query.stepped)
    if want_stepped is not None and card.stepped is not want_stepped:
        return False
    if query.facadebench and card.facadebench_status.value != query.facadebench:
        return False
    if query.q and query.q not in f"{card.id} {card.origin} {card.style} {card.roof}".lower():
        return False
    return True


def _offline_notice(src: DatasetSource) -> str:
    total, train, val, test = _PASSPORT_COUNTS[src]
    parts = [f"{train} train" if train else "", f"{val} val" if val else "",
             f"{test} test" if test else ""]
    split_text = " / ".join(p for p in parts if p)
    return (
        f"Локальная папка для «{_SOURCE_META[src][0]}» не загружена на диск — "
        f"показаны паспортные сводки корпуса ({total:,} шт.: {split_text})."
    ).replace(",", " ")


def _synthetic_page(cfg: Config, query: _FilterQuery, total: int) -> DatasetBrowserResponse:
    # Без отбора читаем только страницу. Варианты фильтров задаёт профиль генератора.
    page = slice(query.offset, query.offset + query.limit)
    cards = _sample_cards(cfg, Source.SYNTHETIC, page)
    rules = cfg.synthetic.spec
    facets = DatasetFacets(
        floors=list(range(1, len(rules.floors_weights) + 1)),
        roofs=sorted({r.value for r in rules.roof_weights} | {c.roof for c in cards}),
        splits=[Split.TRAIN.value, Split.VAL.value],
    )
    return DatasetBrowserResponse(
        source=query.source, total=total, offset=query.offset, limit=query.limit,
        source_on_disk=True, source_notice="", facets=facets, items=cards,
    )


def _list_items(cfg: Config, query: _FilterQuery) -> DatasetBrowserResponse:
    if query.source:
        src = _parse_source(query.source)
        if src is DatasetSource.SYNTHETIC and not any((
            query.split, query.floors is not None, query.roof, query.stepped,
            query.facadebench, query.q,
        )):
            ids = _sample_ids(cfg.data.paths.samples_dir.resolve(), Source.SYNTHETIC)
            if ids:
                return _synthetic_page(cfg, query, len(ids))
        pool = _cards_for_source(cfg, src)
        on_disk = len(pool) > 0
        notice = "" if on_disk else _offline_notice(src)
    else:
        pool = [card for src in DatasetSource for card in _cards_for_source(cfg, src)]
        on_disk = len(pool) > 0
        notice = ""
    matched = [c for c in pool if _matches(c, query)]
    facets = DatasetFacets(
        floors=sorted({c.floors for c in pool if c.floors is not None}),
        roofs=sorted({c.roof for c in pool if c.roof}),
        splits=sorted({c.split for c in pool if c.split}),
    )
    page = matched[query.offset:query.offset + query.limit]
    return DatasetBrowserResponse(
        source=query.source or "all",
        total=len(matched),
        offset=query.offset,
        limit=query.limit,
        source_on_disk=on_disk,
        source_notice=notice,
        facets=facets,
        items=page,
    )


def _load_manual_sample(cfg: Config, item_id: str) -> Sample:
    if item_id in _manual_sample_cache:
        return _manual_sample_cache[item_id]
    samples_dir = cfg.data.paths.samples_dir
    if store.path(samples_dir, Source.MANUAL, item_id).is_file():
        sample = store.read(samples_dir, Source.MANUAL, item_id)
        _manual_sample_cache[item_id] = sample
        return sample
    paths = _manual_toml_paths(cfg)
    if item_id not in paths:
        raise HTTPException(404, refusal_record(Refusal.NO_SAMPLE, item_id))
    _, toml_path = paths[item_id]
    sample, _ = manual.house(manual.read(toml_path), cfg.data.manual)
    _manual_sample_cache[item_id] = sample
    return sample


def _find_e2e_case(item_id: str) -> dict[str, str]:
    case = next((c for c in _e2e_cases() if c["id"] == item_id), None)
    if case is None:
        raise HTTPException(404, refusal_record(Refusal.NO_SAMPLE, item_id))
    return case


def _load_e2e_bundle(cfg: Config, item_id: str) -> tuple[Plan, FacadeSheet]:
    if item_id in _e2e_bundle_cache:
        return _e2e_bundle_cache[item_id]
    case = _find_e2e_case(item_id)
    plan_path = _find_path(case["plan"])
    if not plan_path.is_file():
        raise HTTPException(404, refusal_record(Refusal.NO_SAMPLE, item_id))
    try:
        plan = preprocess(plan_path, Mode.BLIND, cfg.plan)
    except PlanError:
        plan = preprocess(plan_path, Mode.WITH_OPENINGS, cfg.plan)
    spec = stub.spec_model(case["prompt"], cfg.models.spec)
    sheet = pipeline.walls(spec, plan)
    _e2e_bundle_cache[item_id] = (plan, sheet)
    return plan, sheet


def _disk_sample_path(cfg: Config, src: Source, item_id: str) -> Path:
    path = store.path(cfg.data.paths.samples_dir, src, item_id)
    if item_id.startswith("_") or not path.is_file():
        raise HTTPException(404, refusal_record(Refusal.NO_SAMPLE, item_id))
    return path


def _load_disk_sample(cfg: Config, src: Source, item_id: str) -> Sample:
    return Sample.model_validate_json(_disk_sample_path(cfg, src, item_id).read_bytes())


def _load_sheet(cfg: Config, src: DatasetSource, item_id: str) -> FacadeSheet:
    if src is DatasetSource.MANUAL:
        return _load_manual_sample(cfg, item_id).sheet
    if src is DatasetSource.SYNTHETIC:
        return _load_disk_sample(cfg, Source.SYNTHETIC, item_id).sheet
    if src is DatasetSource.BUILDINGNET:
        return _load_disk_sample(cfg, Source.BUILDINGNET, item_id).sheet
    if src is DatasetSource.E2E:
        return _load_e2e_bundle(cfg, item_id)[1]
    raise HTTPException(404, refusal_record(Refusal.NO_SAMPLE, item_id))


def _load_plan_svg(cfg: Config, src: DatasetSource, item_id: str) -> str:
    if src is DatasetSource.RESPLAN:
        path = _resplan_file(cfg, item_id)
        svg_path = _resplan_svg_path(path)
        if svg_path:
            return svg_path.read_text(encoding="utf-8")
        raw = json.loads(path.read_bytes())
        if not raw.get("plan"):
            raise HTTPException(404, refusal_record(Refusal.NO_SAMPLE, item_id))
        return plan_svg.plan_svg(Plan.model_validate(raw["plan"]), cfg)

    if src is DatasetSource.E2E:
        return plan_svg.plan_svg(_load_e2e_bundle(cfg, item_id)[0], cfg)
    if src is DatasetSource.MANUAL:
        plan = _load_manual_sample(cfg, item_id).plan
    elif src is DatasetSource.SYNTHETIC:
        plan = _load_disk_sample(cfg, Source.SYNTHETIC, item_id).plan
    else:
        plan = _load_disk_sample(cfg, Source.BUILDINGNET, item_id).plan
    if plan is None:
        raise HTTPException(404, refusal_record(Refusal.NO_SAMPLE, item_id))
    return plan_svg.plan_svg(plan, cfg)


def _evaluate_facadebench(
    src: DatasetSource, item_id: str, sheet: FacadeSheet
) -> FacadeBenchDetail:
    key = f"{src.value}:{item_id}"
    if key in _fb_cache:
        return _fb_cache[key]
    import facadebench  # noqa: PLC0415 — ленивый импорт: пакет не входит в зависимости genfacade

    raw = sheet.model_dump(mode="json")
    mode = Mode.BLIND.value if src is DatasetSource.E2E else Mode.WITH_OPENINGS.value
    task = facadebench.task_from_sheet(raw, mode=mode)
    report = facadebench.evaluate(raw, task=task, profile="0.2.1")
    failed = [
        name for name, chk in report.checks.items() if chk.status is facadebench.Status.FAIL
    ]
    detail = FacadeBenchDetail(
        status=report.status.value,
        profile=report.profile,
        checks_total=len(report.checks),
        checks_failed=len(failed),
        failed_checks=failed,
    )
    _fb_cache[key] = detail
    return detail


def _stroim_images(cfg: Config, item_id: str) -> list[SourceImageInfo]:
    if not item_id.startswith("st-"):
        return []
    house_num = item_id.removeprefix("st-")
    folder = stroim_dir(cfg) / house_num
    if not folder.is_dir():
        return []
    out: list[SourceImageInfo] = []
    for kind, pattern in (("facade", "facade*.jpg"), ("plan", "plan*.jpg")):
        for path in sorted(folder.glob(pattern)):
            out.append(
                SourceImageInfo(
                    name=path.name,
                    kind=kind,
                    url=f"/api/lab/stroim/{house_num}/{path.name}",
                )
            )
    return out


def _build_item_detail(cfg: Config, src: DatasetSource, item_id: str) -> DatasetItemDetail:
    if src is DatasetSource.MANUAL:
        return _manual_detail(cfg, item_id)
    if src is DatasetSource.E2E:
        return _e2e_detail(cfg, item_id)
    if src is DatasetSource.RESPLAN:
        return _resplan_detail(cfg, item_id)
    return _sample_detail(cfg, src, item_id)


def _sheet_detail(
    card: DatasetItemCard,
    sample: Sample,
    fb: FacadeBenchDetail,
    raw_format: str,
    raw_text: str,
    *,
    source_images: list[SourceImageInfo] | None = None,
    prompt: str | None = None,
    dev82_info: Dev82Row | None = None,
) -> DatasetItemDetail:
    base = f"/api/lab/datasets/item/{card.source.value}/{card.id}"
    return DatasetItemDetail(
        item=card,
        sheet_svg_url=f"{base}/sheet.svg",
        plan_svg_url=f"{base}/plan.svg" if sample.plan is not None else None,
        house3d_url=f"{base}/house3d",
        spec=sample.sheet.spec,
        facadebench=fb,
        raw_format=raw_format,
        raw_text=raw_text[:_RAW_LIMIT],
        source_images=source_images or [],
        prompt=prompt,
        dev82_info=dev82_info,
    )


def _manual_detail(cfg: Config, item_id: str) -> DatasetItemDetail:
    paths = _manual_toml_paths(cfg)
    if item_id not in paths:
        raise HTTPException(404, refusal_record(Refusal.NO_SAMPLE, item_id))
    origin, toml_path = paths[item_id]
    manifest = _load_manifest_splits()
    dev82_map = _load_dev82()
    sample = _load_manual_sample(cfg, item_id)
    fb = _evaluate_facadebench(DatasetSource.MANUAL, item_id, sample.sheet)
    card = _manual_card(item_id, origin, toml_path, manifest, dev82_map)
    return _sheet_detail(
        card,
        sample,
        fb,
        "toml",
        toml_path.read_text(encoding="utf-8"),
        source_images=_stroim_images(cfg, item_id),
        prompt=_load_prompts().get(item_id),
        dev82_info=dev82_map.get(item_id),
    )


def _e2e_detail(cfg: Config, item_id: str) -> DatasetItemDetail:
    case = _find_e2e_case(item_id)
    _, sheet = _load_e2e_bundle(cfg, item_id)
    fb = _evaluate_facadebench(DatasetSource.E2E, item_id, sheet)
    card = next(c for c in _e2e_cards(cfg) if c.id == item_id)
    base = f"/api/lab/datasets/item/{DatasetSource.E2E.value}/{item_id}"
    raw_lines = [f'{k} = {json.dumps(v, ensure_ascii=False)}' for k, v in case.items()]
    return DatasetItemDetail(
        item=card,
        sheet_svg_url=f"{base}/sheet.svg",
        plan_svg_url=f"{base}/plan.svg",
        house3d_url=f"{base}/house3d",
        spec=sheet.spec,
        facadebench=fb,
        raw_format="toml",
        raw_text="\n".join(raw_lines),
        prompt=case["prompt"],
    )


def _resplan_detail(cfg: Config, item_id: str) -> DatasetItemDetail:
    target = _resplan_file(cfg, item_id)
    card = _resplan_card(target)
    return DatasetItemDetail(
        item=card,
        plan_svg_url=card.preview_url,
        facadebench=FacadeBenchDetail(
            status="N/A",
            profile="0.2.1",
            checks_total=0,
            checks_failed=0,
            failed_checks=[],
            note="ResPlan содержит только планы этажей без эталонных фасадов.",
        ),
        raw_format="json" if target.suffix == ".json" else "svg",
        raw_text=target.read_text(encoding="utf-8")[:_RAW_LIMIT],
    )


def _sample_detail(cfg: Config, src: DatasetSource, item_id: str) -> DatasetItemDetail:
    core_src = Source(src.value)
    text = _disk_sample_path(cfg, core_src, item_id).read_text(encoding="utf-8")
    sample = Sample.model_validate_json(text)
    fb = _evaluate_facadebench(src, item_id, sample.sheet)
    card = _sample_card(core_src, json.loads(text))
    card.facadebench_status = _status_to_badge(fb.status)
    return _sheet_detail(card, sample, fb, "json", text)
