"""Извлечение параметров дома (`Step1Response`) по растровому фото-референсу (gf#394).

Гибридная схема:
1. CV-пипетка (`reference_palette.extract_reference_palette`, CPU ~15 мс) снимает с фото
   реальные HEX-цвета крыши, основной стены, контрастных рам и цоколя.
2. Локальная VLM (`Qwen/Qwen2.5-VL-3B-Instruct`, 4-bit, подключается через `GENFACADE_REF_VLM`)
   определяет архитектуру и декор (`style`, `floors`, `roof_kind`, `window_grid`, `shutters`,
   `casing`, `porch_roof`, `wall_decor`, виды материалов) в формате `Step1Response`.
3. Фьюжн объединяет семантику VLM с точными цветами CV-пипетки (не перетирая явные текстовые
   уточнения пользователя). Без GPU/весов работает безопасный CPU-fallback.
"""

import json
import os
import re
import threading
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from genfacade import config, edit
from genfacade.config import Config
from genfacade.models.reference_palette import (
    ReferencePalette,
    extract_reference_palette,
    load_rgb,
)
from genfacade.models.step1_lora import parse_step1_json
from genfacade.models.step1_schema import MaterialPatch, PorchPatch, Step1Patch, Step1Response
from genfacade.schema import PaletteRole, RoofKind, WallDecorKind, WindowGrid

DEFAULT_VLM_MODEL = "Qwen/Qwen2.5-VL-3B-Instruct"
ENV_REF_VLM = "GENFACADE_REF_VLM"

_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_ROOF_ALIASES = {
    "gabled": RoofKind.GABLE,
    "pitched": RoofKind.GABLE,
    "hipped": RoofKind.HIP,
    "half-hip": RoofKind.HALF_HIP,
    "halfhip": RoofKind.HALF_HIP,
    "mono": RoofKind.SHED,
    "monopitch": RoofKind.SHED,
}
_VALID_MAT_KINDS = frozenset({
    "plaster", "brick", "siding", "wood", "stone", "concrete",
    "metal", "metal_roof", "tile_roof", "log", "board_batten",
})
_MAT_ALIASES = {
    "tile": "tile_roof",
    "tiles": "tile_roof",
    "shingle": "tile_roof",
    "shingles": "tile_roof",
    "standing_seam": "metal_roof",
    "timber": "wood",
    "stucco": "plaster",
}

REFERENCE_PROMPT = (
    "Analyze this house facade photo and return ONLY a JSON object (no markdown):\n"
    '{"patch": {...}, "wall_ops": [], "unsupported": [], "reply": "..."}\n'
    "Fill only fields clearly visible in the photo:\n"
    "- style: classic|modern|scandinavian|barnhouse|chalet|russian|russian_timber|"
    "american|craftsman|prairie|mediterranean|english\n"
    "- floors: 1..3; roof_kind: flat|gable|hip|shed|mansard|half_hip\n"
    "- window_grid: none|casement|colonial|craftsman|prairie|arch_fan|transom\n"
    "- shutters, casing, gutters: bool; wall_decor: none|half_timber|quoins|pilasters\n"
    "- porch_roof: {enabled: bool}; chimneys: 0..3; dormers: 0..4; skylights: 0..6\n"
    "- materials: {main|roof|plinth|trim: {kind: plaster|brick|wood|siding|stone|metal|"
    "metal_roof|tile_roof|log|board_batten, color: #rrggbb}}\n"
    "Reply briefly in Russian describing the extracted style and palette."
)

_CACHED_KEY: str | None = None
_CACHE_LOCK = threading.Lock()
_CACHED_PREDICTOR: "Step1ReferencePredictor | None" = None


class Step1ReferencePredictor:
    """Предиктор `фото (+ текст) → Step1Response` с ленивой VLM и CV-пипеткой."""

    def __init__(
        self,
        model_name: str | None = None,
        *,
        max_new_tokens: int = 384,
        max_retries: int = 1,
    ) -> None:
        self.model_name = model_name
        self.max_new_tokens = max_new_tokens
        self.max_retries = max_retries
        self._inference_lock = threading.Lock()
        self._model: Any = None
        self._processor: Any = None
        self.last_raw: str = ""

    def is_vlm_ready(self) -> bool:
        """True, если настроена VLM-модель (или уже загружена в память)."""
        return self._model is not None or bool(self.model_name)

    def predict(
        self,
        image: Path | bytes,
        prompt: str = "",
        state: dict[str, object] | None = None,
        cfg: Config | None = None,
    ) -> tuple[Step1Response, ReferencePalette]:
        """Распознать параметры дома по фото и опциональной текстовой правке."""
        with self._inference_lock:
            return self._predict(image, prompt, state, cfg)

    def _predict(self, image: Path | bytes, prompt: str, state: dict[str, object] | None,
                 cfg: Config | None) -> tuple[Step1Response, ReferencePalette]:
        self.last_raw = ""
        ref_palette = extract_reference_palette(image)
        if not self.is_vlm_ready():
            return _fallback_response(ref_palette, prompt, state, cfg), ref_palette

        for _ in range(self.max_retries + 1):
            raw = self.generate_raw(image, prompt)
            self.last_raw = raw
            parsed = parse_vlm_reference_json(raw)
            if parsed is not None:
                fused = fuse_reference_response(
                    parsed, ref_palette, user_note=prompt, state=state, cfg=cfg
                )
                return fused, ref_palette
        return _fallback_response(ref_palette, prompt, state, cfg), ref_palette

    def generate_raw(self, image: Path | bytes, prompt: str = "") -> str:
        """Сгенерировать сырой ответ VLM для одного фото-референса."""
        self._ensure_loaded()
        import torch  # noqa: PLC0415

        pil_img = load_rgb(image)
        text = REFERENCE_PROMPT
        if prompt.strip():
            text = f"{text}\nUser note (overrides photo where conflicting): {prompt.strip()}"

        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "image", "image": pil_img},
                    {"type": "text", "text": text},
                ],
            }
        ]
        chat_text = self._processor.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        inputs = self._processor(
            text=[chat_text], images=[pil_img], padding=True, return_tensors="pt"
        )
        device = next(self._model.parameters()).device
        inputs = {k: v.to(device) for k, v in inputs.items()}
        with torch.no_grad():
            out_ids = self._model.generate(
                **inputs, max_new_tokens=self.max_new_tokens, do_sample=False
            )
        prompt_len = inputs["input_ids"].shape[1]
        trimmed = out_ids[0][prompt_len:]
        return str(self._processor.decode(trimmed, skip_special_tokens=True)).strip()

    def _ensure_loaded(self) -> None:
        if self._model is not None and self._processor is not None:
            return
        if not self.model_name:
            raise RuntimeError("VLM не задана: укажите model_name или GENFACADE_REF_VLM")
        self._processor, self._model = load_vlm_4bit(self.model_name)


def load_vlm_4bit(model_name: str) -> tuple[Any, Any]:
    """Загрузить Qwen2.5-VL в 4-bit NF4 (на CUDA) или FP32 (на CPU)."""
    import torch  # noqa: PLC0415
    from transformers import (  # noqa: PLC0415
        AutoModelForImageTextToText,
        AutoProcessor,
        BitsAndBytesConfig,
    )

    kwargs: dict[str, Any] = {}
    if torch.cuda.is_available():
        kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.bfloat16,
            bnb_4bit_use_double_quant=True,
        )
        kwargs["device_map"] = {"": 0}
    processor = AutoProcessor.from_pretrained(model_name)
    model: Any = AutoModelForImageTextToText.from_pretrained(model_name, **kwargs)
    model.eval()
    return processor, model


_VALID_STYLES = frozenset({
    "classic", "modern", "scandinavian", "barnhouse", "chalet", "russian",
    "russian_timber", "american", "craftsman", "prairie", "mediterranean", "english",
})
_ROOF_VALUES = {r.value: r for r in RoofKind}
_GRID_VALUES = {g.value: g for g in WindowGrid}
_DECOR_VALUES = {d.value: d for d in WallDecorKind}
_ROLE_VALUES = {r.value: r for r in PaletteRole}


def _extract_json_dict(raw: str) -> dict[str, Any] | None:
    start = raw.find("{")
    end = raw.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        parsed = json.loads(raw[start : end + 1])
    except ValueError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _sanitize_materials(raw_mats: object) -> dict[PaletteRole, MaterialPatch]:
    if not isinstance(raw_mats, dict):
        return {}
    out: dict[PaletteRole, MaterialPatch] = {}
    for k, val in raw_mats.items():
        role = _ROLE_VALUES.get(str(k).strip().lower())
        if role is None:
            continue
        if isinstance(val, str) and _HEX_RE.match(val.strip()):
            out[role] = MaterialPatch(color=val.strip().lower())
            continue
        if not isinstance(val, dict):
            continue
        raw_kind = str(val.get("kind") or "").strip().lower()
        kind = _MAT_ALIASES.get(raw_kind, raw_kind)
        norm_kind = kind if kind in _VALID_MAT_KINDS else None
        raw_col = str(val.get("color") or "").strip().lower()
        norm_col = raw_col if _HEX_RE.match(raw_col) else None
        if norm_kind or norm_col:
            out[role] = MaterialPatch(kind=norm_kind, color=norm_col)
    return out


def _sanitize_counts_and_flags(raw_patch: dict[str, Any], data: dict[str, Any]) -> None:
    for flag in ("shutters", "casing", "gutters"):
        if isinstance(raw_patch.get(flag), bool):
            data[flag] = raw_patch[flag]
    for count_key, hi in (("chimneys", 3), ("dormers", 4), ("skylights", 6)):
        v = raw_patch.get(count_key)
        if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= hi:
            data[count_key] = v
    pr = raw_patch.get("porch_roof")
    if isinstance(pr, bool):
        data["porch_roof"] = PorchPatch(enabled=pr)
    elif isinstance(pr, dict) and isinstance(pr.get("enabled"), bool):
        data["porch_roof"] = PorchPatch(enabled=pr["enabled"])


def _sanitize_patch(raw_patch: dict[str, Any]) -> Step1Patch:
    data: dict[str, Any] = {}
    style = str(raw_patch.get("style") or "").strip().lower()
    if style in _VALID_STYLES:
        data["style"] = style
    floors = raw_patch.get("floors")
    if isinstance(floors, int) and not isinstance(floors, bool) and 1 <= floors <= 3:
        data["floors"] = floors
    rk_str = str(raw_patch.get("roof_kind") or raw_patch.get("roof") or "").strip().lower()
    rk = _ROOF_VALUES.get(rk_str) or _ROOF_ALIASES.get(rk_str)
    if rk is not None:
        data["roof_kind"] = rk
    wg = _GRID_VALUES.get(str(raw_patch.get("window_grid") or "").strip().lower())
    if wg is not None:
        data["window_grid"] = wg
    wd = _DECOR_VALUES.get(str(raw_patch.get("wall_decor") or "").strip().lower())
    if wd is not None:
        data["wall_decor"] = wd
    _sanitize_counts_and_flags(raw_patch, data)
    mats = _sanitize_materials(raw_patch.get("materials"))
    if mats:
        data["materials"] = mats
    return Step1Patch(**data)


def parse_vlm_reference_json(raw: str) -> Step1Response | None:
    """Разобрать сырой JSON от VLM (строго или с мягкой санитизацией полей)."""
    strict = parse_step1_json(raw)
    if strict is not None:
        return strict
    obj = _extract_json_dict(raw)
    if obj is None:
        return None
    raw_patch_obj = obj.get("patch")
    patch_raw: dict[str, Any] = raw_patch_obj if isinstance(raw_patch_obj, dict) else obj
    try:
        patch = _sanitize_patch(patch_raw)
    except ValidationError:
        return None
    if not patch.model_dump(exclude_none=True, exclude_defaults=True):
        return None
    reply = str(obj.get("reply") or "Применил стиль и палитру с фото-референса.").strip()
    return Step1Response(patch=patch, reply=reply)


def fuse_reference_response(
    vlm_resp: Step1Response,
    ref_palette: ReferencePalette,
    *,
    user_note: str = "",
    state: dict[str, object] | None = None,
    cfg: Config | None = None,
) -> Step1Response:
    """Объединить семантику VLM с точными цветами CV-пипетки и текстовой правкой."""
    merged_mats = dict(vlm_resp.patch.materials)
    for role, cv_hex in ref_palette.colors.items():
        cur = merged_mats.get(role)
        merged_mats[role] = MaterialPatch(kind=cur.kind if cur else None, color=cv_hex)

    updates: dict[str, object] = {"materials": merged_mats}
    if ref_palette.vivid and vlm_resp.patch.vivid_palette is None:
        updates["vivid_palette"] = True
    combined = vlm_resp.model_copy(update={"patch": vlm_resp.patch.model_copy(update=updates)})
    return _apply_text_override(combined, user_note, state, cfg, append_reply=False)


def _apply_text_override(
    base_resp: Step1Response,
    prompt: str,
    state: dict[str, object] | None,
    cfg: Config | None,
    *,
    append_reply: bool,
) -> Step1Response:
    if not prompt.strip():
        return base_resp
    text_resp = edit.stub_edit(prompt, state or {}, cfg or config.load())
    patch = _overlay_text_patch(base_resp.patch, text_resp.patch)
    unsupported = list(dict.fromkeys([*base_resp.unsupported, *text_resp.unsupported]))
    reply = f"{base_resp.reply} {text_resp.reply}".strip() if append_reply else base_resp.reply
    return base_resp.model_copy(
        update={
            "patch": patch,
            "wall_ops": base_resp.wall_ops or text_resp.wall_ops,
            "unsupported": unsupported,
            "reply": reply,
        }
    )


def _overlay_text_patch(base: Step1Patch, override: Step1Patch) -> Step1Patch:
    updates: dict[str, object] = {}
    for field_name in Step1Patch.model_fields:
        if field_name == "materials":
            continue
        val = getattr(override, field_name)
        if val is not None:
            updates[field_name] = val
    if override.materials:
        mats = dict(base.materials)
        for role, mp in override.materials.items():
            prev = mats.get(role)
            mats[role] = MaterialPatch(
                kind=mp.kind if mp.kind is not None else (prev.kind if prev else None),
                color=mp.color if mp.color is not None else (prev.color if prev else None),
            )
        updates["materials"] = mats
    return base.model_copy(update=updates) if updates else base


def _fallback_response(
    ref_palette: ReferencePalette,
    prompt: str,
    state: dict[str, object] | None,
    cfg: Config | None,
) -> Step1Response:
    materials = {role: MaterialPatch(color=hex_c) for role, hex_c in ref_palette.colors.items()}
    base_patch = Step1Patch(
        materials=materials,
        vivid_palette=True if ref_palette.vivid else None,
    )
    roles_txt = ", ".join(f"{r.value} {c}" for r, c in ref_palette.colors.items())
    reply = (
        f"Применил палитру с фото-референса ({roles_txt})."
        if roles_txt
        else "Не удалось снять палитру с изображения."
    )
    return _apply_text_override(
        Step1Response(patch=base_patch, reply=reply),
        prompt,
        state,
        cfg,
        append_reply=True,
    )


def reference_predictor_from_env() -> Step1ReferencePredictor:
    """Кешированный предиктор референс-фото по переменной окружения `GENFACADE_REF_VLM`."""
    global _CACHED_KEY, _CACHED_PREDICTOR  # noqa: PLW0603
    with _CACHE_LOCK:
        raw = os.environ.get(ENV_REF_VLM, "").strip()
        if _CACHED_PREDICTOR is None or _CACHED_KEY != raw:
            _CACHED_PREDICTOR = Step1ReferencePredictor(raw or None)
            _CACHED_KEY = raw
        return _CACHED_PREDICTOR
