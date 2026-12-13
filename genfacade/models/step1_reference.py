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

import os
from pathlib import Path
from typing import Any

from genfacade import config, edit
from genfacade.config import Config
from genfacade.models.reference_palette import (
    ReferencePalette,
    extract_reference_palette,
    load_rgb,
)
from genfacade.models.step1_lora import parse_step1_json
from genfacade.models.step1_schema import MaterialPatch, Step1Patch, Step1Response

DEFAULT_VLM_MODEL = "Qwen/Qwen2.5-VL-3B-Instruct"
ENV_REF_VLM = "GENFACADE_REF_VLM"

REFERENCE_PROMPT = (
    "Analyze this house facade photo and return a strict JSON Step1Response:\n"
    '{"patch": {...}, "wall_ops": [], "unsupported": [], "reply": "..."}\n'
    "Fill only fields clearly visible in the photo:\n"
    "- style: classic|modern|scandinavian|barnhouse|chalet|russian|russian_timber|"
    "american|craftsman|prairie|mediterranean|english\n"
    "- floors: 1..3; roof_kind: flat|gable|hip|shed|mansard|half_hip\n"
    "- window_grid: none|casement|colonial|craftsman|prairie|arch_fan|transom\n"
    "- shutters, casing, gutters: bool; wall_decor: none|half_timber|quoins|pilasters\n"
    "- porch_roof: {enabled: bool}; chimneys: 0..3; dormers: 0..4; skylights: 0..6\n"
    "- materials: {main|roof|plinth|trim: {kind: plaster|brick|wood|siding|stone|metal|"
    "shingle|tile, color: #rrggbb}}\n"
    "Reply briefly in Russian describing the extracted style and palette."
)

_CACHED_KEY: str | None = None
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
        self._model: Any = None
        self._processor: Any = None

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
        ref_palette = extract_reference_palette(image)
        if not self.is_vlm_ready():
            return _fallback_response(ref_palette, prompt, state, cfg), ref_palette

        for _ in range(self.max_retries + 1):
            raw = self.generate_raw(image, prompt)
            parsed = parse_step1_json(raw)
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
        import torch  # noqa: PLC0415
        from transformers import (  # noqa: PLC0415
            AutoModelForImageTextToText,
            AutoProcessor,
            BitsAndBytesConfig,
        )

        use_cuda = torch.cuda.is_available()
        kwargs: dict[str, Any] = {}
        if use_cuda:
            kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_compute_dtype=torch.bfloat16,
                bnb_4bit_use_double_quant=True,
            )
            kwargs["device_map"] = {"": 0}
        self._processor = AutoProcessor.from_pretrained(self.model_name)
        self._model = AutoModelForImageTextToText.from_pretrained(self.model_name, **kwargs)
        self._model.eval()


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
    raw = os.environ.get(ENV_REF_VLM, "").strip()
    if _CACHED_PREDICTOR is None or _CACHED_KEY != raw:
        _CACHED_KEY = raw
        _CACHED_PREDICTOR = Step1ReferencePredictor(raw or None)
    return _CACHED_PREDICTOR
