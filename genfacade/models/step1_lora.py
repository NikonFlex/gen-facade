"""Инференс QLoRA-модели шага 1 (gf#575) и безопасный fallback на `stub_edit`.

Модуль разбирает сырой JSON-ответ LLM (`parse_step1_json`) и предоставляет `Step1Predictor`:
по умолчанию без пути к адаптеру работает `edit.stub_edit` (0 мс); при наличии папки адаптера
модель `Qwen/Qwen3-4B-Instruct-2507` + LoRA грузится лениво и делает до `max_retries` попыток
выдать валидный `Step1Response`, откатываясь на `stub_edit` только при аппаратном сбое.
"""

import contextlib
import gc
import json
import logging
import os
import re
import sys
import threading
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from genfacade import edit
from genfacade.config import Config
from genfacade.models.step1_schema import Step1Response
from genfacade.models.stub import ModelError
from genfacade.schema import PaletteRole, Refusal
from genfacade.train.step1_corpus import REQUEST_SPLIT, STATE_HEADER, SYSTEM_PROMPT

DEFAULT_BASE_MODEL = "Qwen/Qwen3-4B-Instruct-2507"
ADAPTER_ENV_VAR = "GENFACADE_STEP1_ADAPTER"

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)
_CACHE_LOCK = threading.Lock()
_CACHED_PREDICTOR: tuple[str, "Step1Predictor"] | None = None


def format_step1_messages(
    prompt: str,
    state: dict[str, object] | None = None,
) -> list[dict[str, str]]:
    """Собрать chat-сообщения шага 1 в том же формате, на котором обучалась LoRA."""
    if state is None:
        user_content = prompt
    else:
        state_json = json.dumps(state, ensure_ascii=False, separators=(",", ":"))
        user_content = f"{STATE_HEADER}{state_json}{REQUEST_SPLIT}{prompt}"
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


def parse_step1_json(raw_text: str) -> Step1Response | None:
    """Извлечь первый валидный JSON-объект `Step1Response` из ответа модели или вернуть None."""
    cleaned = _strip_code_fences(raw_text).strip()
    if not cleaned:
        return None
    decoder = json.JSONDecoder()
    pos = cleaned.find("{")
    while pos != -1:
        parsed = _decode_at(decoder, cleaned, pos)
        if parsed is not None:
            return parsed
        pos = cleaned.find("{", pos + 1)
    return None


def _strip_code_fences(raw_text: str) -> str:
    match = _FENCE_RE.search(raw_text)
    return match.group(1) if match is not None else raw_text


def _decode_at(decoder: json.JSONDecoder, text: str, pos: int) -> Step1Response | None:
    try:
        obj, _ = decoder.raw_decode(text, pos)
    except json.JSONDecodeError:
        return None
    if not isinstance(obj, dict):
        return None
    try:
        return Step1Response.model_validate(obj)
    except ValidationError:
        return None


def _hardware_failure(exc: Exception) -> bool:
    if isinstance(exc, MemoryError):
        return True
    # При аппаратном сбое torch уже загружен. Сбой импорта или произвольный
    # RuntimeError не являются причиной незаметно менять предиктор.
    torch = sys.modules.get("torch")
    return any(isinstance(exc, getattr(module, name, ())) for module, name in (
        (torch, "OutOfMemoryError"), (torch, "AcceleratorError"),
        (getattr(torch, "cuda", None), "CudaError")))


def _decoding_schema() -> dict[str, Any]:
    """LMFE проверяет enum и properties, но не границы чисел и propertyNames."""
    schema = Step1Response.model_json_schema()
    patch = schema["$defs"]["Step1Patch"]["properties"]
    for field in patch.values():
        for variant in field.get("anyOf", []):
            if variant.get("type") == "integer" and "minimum" in variant and "maximum" in variant:
                variant["enum"] = list(range(variant["minimum"], variant["maximum"] + 1))
    materials = patch["materials"]
    item = materials["additionalProperties"]
    materials.update(properties={role.value: item for role in PaletteRole},
                     additionalProperties=False)
    return schema


def _validated(raw: str) -> Step1Response | None:
    """Закрываем оборванные скобки, но не удаляем поля и не принимаем вложенный патч за ответ."""
    text = _strip_code_fences(raw).strip()
    if not text.startswith("{") or text == "{":
        return None
    for suffix in ("", "}", "}}", "]}", "}]}", "}}}", "}}}}"):
        try:
            return Step1Response.model_validate_json(text + suffix)
        except ValidationError:
            continue
    return None


def _strict_schema_valid(raw: str) -> bool:
    """True, если сырой greedy-вывод строго валиден по Step1Response JSON (эквивалентно LMFE)."""
    text = raw.strip()
    if not text.startswith("{") or not text.endswith("}"):
        return False
    try:
        Step1Response.model_validate_json(text)
    except ValidationError:
        return False
    return True


def _constrained(raw: str) -> str:
    parsed = _validated(raw)
    # Оценка должна видеть срыв, а не засчитывать пустой ответ.
    return parsed.model_dump_json(exclude_none=True) if parsed is not None else ""


class Step1Predictor:
    """Предиктор шага 1: QLoRA Qwen3-4B-Instruct-2507 с retry и fallback на `stub_edit`."""

    def __init__(
        self,
        adapter_dir: Path | str | None = None,
        base_model: str = DEFAULT_BASE_MODEL,
        max_retries: int = 2,
        max_new_tokens: int = 384,
    ) -> None:
        self.adapter_dir: Path | None = Path(adapter_dir) if adapter_dir is not None else None
        self.base_model = base_model
        self.allow_base_only = False
        self.fallback_to_stub = True
        self.lazy_grammar = False
        self.invalid_json = False
        self.max_retries = max(1, max_retries)
        self.max_new_tokens = max_new_tokens
        self._inference_lock = threading.Lock()
        self._model: Any = None
        self._tokenizer: Any = None
        self._token_data: Any = None

    def has_adapter(self) -> bool:
        """True, если путь к обученному LoRA-адаптеру задан и существует на диске."""
        return self.adapter_dir is not None and self.adapter_dir.is_dir()

    def infer_only(self, prompt: str, state: dict[str, object] | None) -> Step1Response:
        """Никакого текстового разбора при сбое модели."""
        if not self.has_adapter():
            raise ModelError(Refusal.MODEL_MISSING, "Не подключён адаптер Qwen.")
        messages = format_step1_messages(prompt, state)
        with self._inference_lock:
            for attempt in range(self.max_retries):
                try:
                    result = _validated(self._generate_raw(messages, attempt))
                except (MemoryError, RuntimeError, OSError) as exc:
                    raise ModelError(Refusal.MODEL_NO_ANSWER, "Qwen недоступна.") from exc
                if result and (state is not None or not result.action):
                    return result
        raise ModelError(Refusal.MODEL_NO_ANSWER, "Неверный формат ответа Qwen.")

    def predict(
        self,
        prompt: str,
        state: dict[str, object] | None,
        cfg: Config,
    ) -> Step1Response:
        """В оценке allow_base_only разрешает базовую LLM, fallback_to_stub отключает подмену."""
        self.invalid_json = False
        guarded = edit.guard_prompt(prompt)
        if guarded is not None:
            return guarded
        if not self.has_adapter() and not (self.allow_base_only and self.adapter_dir is None):
            if not self.fallback_to_stub:
                raise FileNotFoundError(f"Нет адаптера {self.adapter_dir}")
            return edit.stub_edit(prompt, state or {}, cfg)
        messages = format_step1_messages(prompt, state)
        for attempt in range(self.max_retries):
            try:
                with self._inference_lock:
                    raw = self._generate_raw(messages, attempt)
            except (MemoryError, RuntimeError) as exc:
                if not self.fallback_to_stub or not _hardware_failure(exc):
                    raise
                logging.getLogger(__name__).exception("Шаг 1: переход на stub_edit")
                fallback = edit.stub_edit(prompt, state or {}, cfg)
                fallback._fallback = True
                return fallback
            if (parsed := _validated(raw)) is not None:
                return parsed
        self.invalid_json = True
        if self.fallback_to_stub:
            raise ModelError(Refusal.MODEL_NO_ANSWER, "Шаг 1: модель не выдала Step1Response")
        return Step1Response()

    def _grammar(self, tokenizer: Any) -> Any:
        """Общий индекс словаря, отдельное состояние грамматики на каждый generate."""
        from lmformatenforcer import JsonSchemaParser  # noqa: PLC0415
        from lmformatenforcer.integrations import transformers  # noqa: PLC0415

        if self._token_data is None:
            self._token_data = transformers.build_token_enforcer_tokenizer_data(tokenizer)
        return transformers.build_transformers_prefix_allowed_tokens_fn(
            self._token_data, JsonSchemaParser(_decoding_schema())
        )

    def generate_raw(
        self,
        prompt: str,
        state: dict[str, object] | None = None,
        attempt: int = 0,
    ) -> str:
        """Сырой текстовый ответ модели (используется в zero-shot / QLoRA оценке)."""
        messages = format_step1_messages(prompt, state)
        return _constrained(self._generate_raw(messages, attempt))

    def _run_chunk(
        self,
        model: Any,
        tokenizer: Any,
        prompts: list[str],
        *,
        constrained: bool,
        device: Any,
        amp: Any,
        torch_mod: Any,
    ) -> tuple[list[str], float]:
        import time  # noqa: PLC0415

        t0 = time.perf_counter()
        inputs = tokenizer(prompts, return_tensors="pt", padding=True)
        inputs = {k: v.to(device) if hasattr(v, "to") else v for k, v in inputs.items()}
        prompt_len = inputs["input_ids"].shape[1]
        gen_kw: dict[str, Any] = {
            "max_new_tokens": self.max_new_tokens,
            "do_sample": False,
            "pad_token_id": tokenizer.pad_token_id,
        }
        if constrained:
            gen_kw["prefix_allowed_tokens_fn"] = self._grammar(tokenizer)
        with torch_mod.no_grad(), amp:
            gen = model.generate(**inputs, **gen_kw)
        per_ms = (time.perf_counter() - t0) * 1000.0 / max(len(prompts), 1)
        texts = [str(tokenizer.decode(row[prompt_len:], skip_special_tokens=True)) for row in gen]
        return texts, per_ms

    def generate_batch(
        self,
        items: list[tuple[str, dict[str, object] | None]],
        batch_size: int = 8,
    ) -> list[tuple[str, float]]:
        """Батчевая генерация с left-padding и сортировкой по длине для быстрой оценки на GPU."""
        import torch  # noqa: PLC0415

        model, tokenizer = self._ensure_loaded()
        prev_side = getattr(tokenizer, "padding_side", "right")
        tokenizer.padding_side = "left"
        device = next(model.parameters()).device
        amp = _amp_ctx(torch)
        prompts_all = [
            tokenizer.apply_chat_template(
                format_step1_messages(p, s), tokenize=False, add_generation_prompt=True,
            )
            for p, s in items
        ]
        order = sorted(range(len(items)), key=lambda i: len(prompts_all[i]))
        out: list[tuple[str, float]] = [("", 0.0)] * len(items)
        try:
            for start in range(0, len(order), batch_size):
                idxs = order[start:start + batch_size]
                chunk_prompts = [prompts_all[i] for i in idxs]
                raws, per_ms = self._run_chunk(
                    model,
                    tokenizer,
                    chunk_prompts,
                    constrained=not self.lazy_grammar,
                    device=device,
                    amp=amp,
                    torch_mod=torch,
                )
                if self.lazy_grammar:
                    bad = [pos for pos, txt in enumerate(raws) if not _strict_schema_valid(txt)]
                    if bad:
                        fixed, retry_ms = self._run_chunk(
                            model,
                            tokenizer,
                            [chunk_prompts[pos] for pos in bad],
                            constrained=True,
                            device=device,
                            amp=amp,
                            torch_mod=torch,
                        )
                        for pos, txt in zip(bad, fixed, strict=True):
                            raws[pos] = txt
                        per_ms += retry_ms * len(bad) / max(len(idxs), 1)
                for i, txt in zip(idxs, raws, strict=True):
                    out[i] = (_constrained(txt), per_ms)
        finally:
            tokenizer.padding_side = prev_side
        return out

    def _ensure_loaded(self) -> tuple[Any, Any]:
        if self._model is not None and self._tokenizer is not None:
            return self._model, self._tokenizer
        if self.adapter_dir is not None and not self.has_adapter():
            raise FileNotFoundError(f"Нет адаптера {self.adapter_dir}")
        import torch  # noqa: PLC0415
        import transformers  # noqa: PLC0415

        tokenizer = transformers.AutoTokenizer.from_pretrained(self.base_model)
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token
        kwargs: dict[str, Any] = {"device_map": {"": 0} if torch.cuda.is_available() else "auto"}
        if torch.cuda.is_available():
            kwargs["quantization_config"] = transformers.BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_use_double_quant=True,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_compute_dtype=torch.bfloat16,
            )
        model: Any = transformers.AutoModelForCausalLM.from_pretrained(self.base_model, **kwargs)
        if self.adapter_dir is not None:
            import peft  # noqa: PLC0415

            model = peft.PeftModel.from_pretrained(model, str(self.adapter_dir))
        model.eval()
        self._model = model
        self._tokenizer = tokenizer
        return model, tokenizer

    def unload(self) -> None:
        """Освободить VRAM после серии инференсов, чтобы следующий этап не оффлоадился на CPU."""
        self._model = None
        self._tokenizer = None
        self._token_data = None
        gc.collect()
        try:
            import torch  # noqa: PLC0415

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except ImportError:
            pass

    def _generate_raw(self, messages: list[dict[str, str]], attempt: int) -> str:
        import torch  # noqa: PLC0415

        model, tokenizer = self._ensure_loaded()
        prompt_text = tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
        )
        inputs = tokenizer(prompt_text, return_tensors="pt")
        device = next(model.parameters()).device
        inputs = {k: v.to(device) for k, v in inputs.items()}
        gen_kwargs: dict[str, Any] = {
            "max_new_tokens": self.max_new_tokens,
            "do_sample": attempt > 0,
            "prefix_allowed_tokens_fn": self._grammar(tokenizer),
            "pad_token_id": tokenizer.pad_token_id,
        }
        if attempt > 0:
            gen_kwargs["temperature"] = 0.2
        with torch.no_grad(), _amp_ctx(torch):
            output_ids = model.generate(**inputs, **gen_kwargs)
        prompt_len = inputs["input_ids"].shape[1]
        generated = output_ids[0][prompt_len:]
        return str(tokenizer.decode(generated, skip_special_tokens=True))


def _amp_ctx(torch: Any) -> Any:
    return (
        torch.amp.autocast("cuda", dtype=torch.bfloat16)
        if torch.cuda.is_available()
        else contextlib.nullcontext()
    )


def predictor_from_env() -> Step1Predictor:
    """Вернуть кешированный `Step1Predictor` по `GENFACADE_STEP1_ADAPTER` (или fallback)."""
    global _CACHED_PREDICTOR  # noqa: PLW0603
    with _CACHE_LOCK:
        local = Path("data/models/step1-lora-v3")
        raw = os.environ.get(ADAPTER_ENV_VAR, str(local) if local.is_dir() else "").strip()
        if _CACHED_PREDICTOR is not None and _CACHED_PREDICTOR[0] == raw:
            return _CACHED_PREDICTOR[1]
        predictor = Step1Predictor(adapter_dir=Path(raw) if raw else None)
        _CACHED_PREDICTOR = (raw, predictor)
        return predictor
