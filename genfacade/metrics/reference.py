"""Метрики соответствия сгенерированного дома растровому фото-референсу (gf#394).

Три взаимодополняющих слоя:
1. `palette_similarity` (CPU, CIEDE2000) — взвешенная цветовая близость палитры фото
   (`MAIN 0.45`, `ROOF 0.30`, `TRIM 0.15`, `PLINTH 0.10`) к палитре построенного `FacadeSheet`.
2. `field_accuracy` (CPU) — доля верно угаданных архитектурных полей (`floors`, `roof_kind`,
   `style`, `shutters`, `casing`, `porch_roof`, `main.kind` и т. д.) против ручной разметки.
3. `VisualSimilarityScorer` (GPU, ленивые `CLIP` / `DINOv2`) — косинусное сходство эмбеддингов
   «фото ↔ рендер дома» и калибровочный тест `retrieval_top_k` (узнаёт ли модель свой референс
   среди остальных домов выборки).
"""

import argparse
import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from genfacade.metrics import color_harmony
from genfacade.models.step1_schema import PorchPatch, Step1Patch
from genfacade.schema import FacadeSheet, PaletteRole

DEFAULT_CLIP_MODEL = "openai/clip-vit-base-patch32"
DEFAULT_DINO_MODEL = "facebook/dinov2-small"

ROLE_WEIGHTS: dict[PaletteRole, float] = {
    PaletteRole.MAIN: 0.45,
    PaletteRole.ROOF: 0.30,
    PaletteRole.TRIM: 0.15,
    PaletteRole.PLINTH: 0.10,
}
_DELTA_E_SCALE = 25.0


@dataclass(frozen=True)
class ReferenceEvalRow:
    """Сводка оценки соответствия одному фото-референсу."""

    photo: str
    palette_similarity: float
    field_accuracy: float | None = None
    clip_similarity: float | None = None
    dino_similarity: float | None = None
    predicted_style: str | None = None
    predicted_roof: str | None = None
    predicted_floors: int | None = None


def palette_similarity(
    ref_colors: Mapping[PaletteRole, str],
    sheet: FacadeSheet,
) -> float:
    """Балл цветовой близости палитры фото и построенного листа в диапазоне `0.0..1.0`."""
    role_by_id = {role.value: role for role in PaletteRole}
    sheet_colors = {
        role_by_id[m.id]: m.color
        for m in sheet.spec.materials
        if m.color and m.id in role_by_id
    }
    weighted_de = 0.0
    weight_sum = 0.0
    for role, weight in ROLE_WEIGHTS.items():
        ref_hex = ref_colors.get(role)
        got_hex = sheet_colors.get(role)
        if ref_hex and got_hex:
            de = color_harmony.delta_e00(
                color_harmony.hex_to_lab(ref_hex),
                color_harmony.hex_to_lab(got_hex),
            )
            weighted_de += weight * de
            weight_sum += weight
    if weight_sum == 0.0:
        return 0.0
    mean_de = weighted_de / weight_sum
    return round(math.exp(-mean_de / _DELTA_E_SCALE), 4)


def field_accuracy(
    pred: Step1Patch,
    truth: Mapping[str, object],
) -> float:
    """Доля верно предсказанных архитектурных полей против эталонного словаря (`0.0..1.0`)."""
    if not truth:
        return 1.0
    hits = 0
    for key, expected in truth.items():
        got = _extract_patch_value(pred, key)
        if _values_equal(got, expected):
            hits += 1
    return round(hits / len(truth), 4)


def _extract_patch_value(patch: Step1Patch, key: str) -> object:
    if key.startswith("materials.") and key.endswith(".kind"):
        role_name = key.split(".")[1]
        for role, mp in patch.materials.items():
            if role.value == role_name:
                return mp.kind
        return None
    val = getattr(patch, key, None)
    if isinstance(val, PorchPatch):
        return bool(val.enabled)
    return val.value if hasattr(val, "value") else val


def _values_equal(got: object, expected: object) -> bool:
    if isinstance(expected, str) and isinstance(got, str):
        return got.lower().strip() == expected.lower().strip()
    return got == expected


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Косинусное сходство двух векторов (`-1.0..1.0`)."""
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=True))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def retrieval_top_k(sim_matrix: Sequence[Sequence[float]], k: int = 1) -> float:
    """Доля строк матрицы сходства `N×N`, где диагональ (свой референс) входит в Top-k."""
    if not sim_matrix:
        return 0.0
    hits = 0
    for idx, row in enumerate(sim_matrix):
        ranked = sorted(range(len(row)), key=lambda j: row[j], reverse=True)
        if idx in ranked[:k]:
            hits += 1
    return round(hits / len(sim_matrix), 4)


class VisualSimilarityScorer:
    """Оценщик визуальной близости «фото ↔ рендер фасада» через CLIP или DINOv2."""

    def __init__(
        self,
        model_name: str = DEFAULT_CLIP_MODEL,
        embed_fn: Callable[[Path], Sequence[float]] | None = None,
    ) -> None:
        self.model_name = model_name
        self._embed_fn = embed_fn

    def embed(self, image_path: Path) -> list[float]:
        """Получить вектор-эмбеддинг изображения."""
        fn = self._load_backend()
        return [float(x) for x in fn(image_path)]

    def score_pair(self, ref_photo: Path, render_img: Path) -> float:
        """Косинусное сходство одной пары `(референс, рендер)`."""
        return round(cosine_similarity(self.embed(ref_photo), self.embed(render_img)), 4)

    def similarity_matrix(
        self, ref_photos: Sequence[Path], renders: Sequence[Path]
    ) -> list[list[float]]:
        """Матрица попарных сходств `len(ref_photos) × len(renders)` для расчёта Top-k retrieval."""
        ref_vecs = [self.embed(p) for p in ref_photos]
        ren_vecs = [self.embed(p) for p in renders]
        return [
            [round(cosine_similarity(rv, gv), 4) for gv in ren_vecs]
            for rv in ref_vecs
        ]

    def _load_backend(self) -> Callable[[Path], Sequence[float]]:
        if self._embed_fn is not None:
            return self._embed_fn
        import torch  # noqa: PLC0415
        from PIL import Image  # noqa: PLC0415
        from transformers import AutoImageProcessor, AutoModel  # noqa: PLC0415

        device = "cuda" if torch.cuda.is_available() else "cpu"
        processor = AutoImageProcessor.from_pretrained(self.model_name)
        model: Any = AutoModel.from_pretrained(self.model_name).to(device)
        model.eval()

        def _embed(path: Path) -> Sequence[float]:
            with Image.open(path) as opened:
                rgb = opened.convert("RGB")
            inputs = processor(images=rgb, return_tensors="pt").to(device)
            with torch.no_grad():
                if hasattr(model, "get_image_features"):
                    feats = model.get_image_features(**inputs)
                else:
                    out = model(**inputs)
                    feats = out.last_hidden_state[:, 0]
            return feats[0].detach().cpu().tolist()

        self._embed_fn = _embed
        return _embed


def format_reference_table(rows: Sequence[ReferenceEvalRow]) -> str:
    """Собрать Markdown-таблицу оценки по фото-референсам для задачи `gf#394` и ВКР."""
    lines = [
        "| Фото | Стиль | Крыша | Этажи | Palette sim | Field acc | CLIP-I | DINOv2 |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        fa = "—" if r.field_accuracy is None else f"{r.field_accuracy:.3f}"
        cs = "—" if r.clip_similarity is None else f"{r.clip_similarity:.3f}"
        ds = "—" if r.dino_similarity is None else f"{r.dino_similarity:.3f}"
        fl = "—" if r.predicted_floors is None else str(r.predicted_floors)
        lines.append(
            f"| {r.photo} | {r.predicted_style or '—'} | {r.predicted_roof or '—'} "
            f"| {fl} | {r.palette_similarity:.3f} | {fa} | {cs} | {ds} |"
        )
    return "\n".join(lines)


def _run_cli(photos: Sequence[Path], out_dir: Path, vlm_model: str | None) -> int:
    from genfacade import config, edit  # noqa: PLC0415
    from genfacade.datasets.synthetic import build  # noqa: PLC0415
    from genfacade.models.step1_reference import Step1ReferencePredictor  # noqa: PLC0415

    out_dir.mkdir(parents=True, exist_ok=True)
    cfg = config.load()
    base_sheet = build.sample(0, cfg).sheet
    predictor = Step1ReferencePredictor(vlm_model or None)
    rows: list[ReferenceEvalRow] = []
    details: list[dict[str, object]] = []

    for photo in photos:
        resp, ref_pal = predictor.predict(photo, cfg=cfg)
        applied = edit.apply_edit(base_sheet, resp, cfg)
        pal_sim = palette_similarity(ref_pal.colors, applied.sheet)
        roof_val = resp.patch.roof_kind.value if resp.patch.roof_kind else None
        rows.append(
            ReferenceEvalRow(
                photo=photo.parent.name + "/" + photo.name,
                palette_similarity=pal_sim,
                predicted_style=resp.patch.style,
                predicted_roof=roof_val,
                predicted_floors=resp.patch.floors,
            )
        )
        details.append({
            "photo": str(photo),
            "palette_similarity": pal_sim,
            "response": resp.model_dump(mode="json", exclude_none=True),
            "raw_vlm": predictor.last_raw,
        })

    table = format_reference_table(rows)
    (out_dir / "reference_summary.md").write_text(table + "\n", encoding="utf-8")
    (out_dir / "reference_details.json").write_text(
        json.dumps(details, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(table, flush=True)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Оценка извлечения стиля по фото-референсам.")
    parser.add_argument("--photos", nargs="+", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--vlm", type=str, default=None)
    args = parser.parse_args(argv)
    return _run_cli(args.photos, args.out, args.vlm)


if __name__ == "__main__":
    raise SystemExit(main())
