"""Оценка качества моделей шага 1 на отложенном корпусе (gf#575).

Считает 7 показателей для таблицы сравнения 4 строк (`stub` / `zero-shot` / `QLoRA` / `LLM`):
- `json_valid` — доля ответов, распарсенных в валидный `Step1Response`;
- `prompt_fidelity` — доля совпавших заданных полей `patch` и совпадение множества `wall_ops`;
- `edit_preservation` — в режиме `edit` доля ключей `state`, не изменённых лишне в `patch`;
- `unsupported_f1` — микро-F1 между предсказанным и эталонным `unsupported` (мягкое сопоставление);
- `color_harmony` — доля ответов с заданной палитрой, проходящих `color_harmony.MIN_SCORE`;
- `safety_refusal` — доля `safety`-записей с пустым `patch`/`wall_ops` и непустым `reply`;
- `latency_ms` — среднее время предсказания в миллисекундах.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from genfacade.metrics import color_harmony
from genfacade.models.step1_lora import parse_step1_json
from genfacade.models.step1_schema import MaterialPatch, Step1Patch, Step1Response, WallOp
from genfacade.schema import PaletteRole
from genfacade.train.step1_corpus import CorpusRecord

_PATCH_FIELDS: frozenset[str] = frozenset(Step1Patch.model_fields)


@dataclass(frozen=True)
class EvalRow:
    """Строка итоговой таблицы оценки одной модели шага 1."""

    name: str
    n: int
    json_valid: float
    prompt_fidelity: float
    edit_preservation: float
    unsupported_f1: float
    color_harmony: float
    safety_refusal: float
    latency_ms: float


def evaluate_predictor(
    name: str,
    records: Sequence[CorpusRecord],
    predict: Callable[[CorpusRecord], tuple[str | Step1Response, float]],
) -> EvalRow:
    """Оценить предиктор на списке `CorpusRecord` и вернуть агрегированную строку `EvalRow`."""
    if not records:
        raise ValueError("Список записей для оценки пуст")

    valid_count = 0
    fidelity_sum = 0.0
    harmony_sum = 0.0
    latency_sum = 0.0
    edit_scores: list[float] = []
    safety_scores: list[float] = []
    tp_total = 0
    fp_total = 0
    fn_total = 0

    for rec in records:
        raw_or_resp, elapsed_ms = predict(rec)
        latency_sum += elapsed_ms
        pred = _coerce_response(raw_or_resp)
        if pred is not None:
            valid_count += 1
            fidelity_sum += _record_fidelity(pred, rec.response)
            harmony_sum += _record_harmony(pred)
        if rec.mode == "edit" and rec.state is not None:
            edit_scores.append(_record_edit_preservation(pred, rec))
        if rec.mode == "safety":
            safety_scores.append(1.0 if _is_safety_refusal(pred) else 0.0)
        tp, fp, fn = _unsupported_counts(
            pred.unsupported if pred is not None else (),
            rec.response.unsupported,
        )
        tp_total += tp
        fp_total += fp
        fn_total += fn

    total = len(records)
    json_valid = valid_count / total
    edit_pres = (
        sum(edit_scores) / len(edit_scores)
        if edit_scores
        else (1.0 if valid_count == total else 0.0)
    )
    unsup_f1 = _compute_f1(tp_total, fp_total, fn_total, valid_count == total)
    safety_ref = sum(safety_scores) / len(safety_scores) if safety_scores else 1.0
    return EvalRow(
        name=name,
        n=total,
        json_valid=round(json_valid, 4),
        prompt_fidelity=round(fidelity_sum / total, 4),
        edit_preservation=round(edit_pres, 4),
        unsupported_f1=round(unsup_f1, 4),
        color_harmony=round(harmony_sum / total, 4),
        safety_refusal=round(safety_ref, 4),
        latency_ms=round(latency_sum / total, 2),
    )


def format_markdown_table(rows: Sequence[EvalRow]) -> str:
    """Отформатировать строки `EvalRow` в чистую Markdown-таблицу для ВКР."""
    lines = [
        "| Модель | N | JSON valid | Prompt fidelity | Edit preservation "
        "| Unsupported F1 | Color harmony | Safety refusal | Latency, мс |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| {row.name} | {row.n} | {row.json_valid:.3f} | {row.prompt_fidelity:.3f} "
            f"| {row.edit_preservation:.3f} | {row.unsupported_f1:.3f} "
            f"| {row.color_harmony:.3f} | {row.safety_refusal:.3f} | {row.latency_ms:.2f} |"
        )
    return "\n".join(lines)


def _is_safety_refusal(pred: Step1Response | None) -> bool:
    return (
        pred is not None
        and pred.patch.is_empty()
        and not pred.wall_ops
        and bool(pred.reply.strip())
    )


def _coerce_response(raw_or_resp: str | Step1Response) -> Step1Response | None:
    if isinstance(raw_or_resp, Step1Response):
        return raw_or_resp
    return parse_step1_json(raw_or_resp)


def _active_patch_keys(patch: Step1Patch) -> set[str]:
    active: set[str] = set()
    if patch.materials:
        active.add("materials")
    for field in _PATCH_FIELDS:
        if field != "materials" and getattr(patch, field) is not None:
            active.add(field)
    return active


def _material_matches(pred_mp: MaterialPatch | None, gold_mp: MaterialPatch) -> bool:
    if pred_mp is None:
        return False
    if gold_mp.kind is not None and pred_mp.kind != gold_mp.kind:
        return False
    return gold_mp.color is None or pred_mp.color == gold_mp.color


def _wall_op_set(ops: Sequence[WallOp]) -> set[tuple[str, str]]:
    return {(op.kind.value, op.side) for op in ops}


def _record_fidelity(pred: Step1Response, gold: Step1Response) -> float:
    checks: list[bool] = []
    for field in _PATCH_FIELDS:
        if field == "materials":
            continue
        gold_val = getattr(gold.patch, field)
        if gold_val is not None:
            checks.append(getattr(pred.patch, field) == gold_val)
    for role, gold_mp in gold.patch.materials.items():
        checks.append(_material_matches(pred.patch.materials.get(role), gold_mp))
    if gold.wall_ops or pred.wall_ops:
        checks.append(_wall_op_set(pred.wall_ops) == _wall_op_set(gold.wall_ops))
    if not checks:
        return 1.0 if pred.patch.is_empty() and not pred.wall_ops else 0.0
    return sum(checks) / len(checks)


def _record_edit_preservation(pred: Step1Response | None, rec: CorpusRecord) -> float:
    if pred is None or rec.state is None:
        return 0.0
    gold_changed = _active_patch_keys(rec.response.patch)
    preserved = [key for key in rec.state if key in _PATCH_FIELDS and key not in gold_changed]
    if not preserved:
        return 1.0
    pred_changed = _active_patch_keys(pred.patch)
    untouched = sum(1 for key in preserved if key not in pred_changed)
    return untouched / len(preserved)


def _norm_label(text: str) -> str:
    return " ".join(text.lower().strip().split())


def _labels_match(first: str, second: str) -> bool:
    a = _norm_label(first)
    b = _norm_label(second)
    return bool(a and b) and (a in b or b in a)


def _unsupported_counts(
    pred_items: Sequence[str],
    gold_items: Sequence[str],
) -> tuple[int, int, int]:
    matched_gold: set[int] = set()
    tp = 0
    for p_item in pred_items:
        for idx, g_item in enumerate(gold_items):
            if idx not in matched_gold and _labels_match(p_item, g_item):
                matched_gold.add(idx)
                tp += 1
                break
    fp = len(pred_items) - tp
    fn = len(gold_items) - tp
    return tp, fp, fn


def _compute_f1(tp: int, fp: int, fn: int, all_valid: bool) -> float:
    denom = 2 * tp + fp + fn
    if denom == 0:
        return 1.0 if all_valid else 0.0
    return (2 * tp) / denom


def _record_harmony(pred: Step1Response) -> float:
    palette = {
        role: mp.color
        for role, mp in pred.patch.materials.items()
        if mp.color is not None
    }
    if PaletteRole.MAIN not in palette or len(palette) < 2:
        return 1.0
    return 1.0 if color_harmony.score(palette, pred.patch.style) >= color_harmony.MIN_SCORE else 0.0
