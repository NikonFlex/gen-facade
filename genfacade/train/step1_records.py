"""Формат JSONL и проверки корпуса шага 1, независимые от способа генерации."""

import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from genfacade import color_harmony
from genfacade.config import Config
from genfacade.models.step1_schema import Step1Response, WallOpKind
from genfacade.schema import NONE_KIND, PaletteRole, RoofKind
from genfacade.train.step1_phrases import SYSTEM_PROMPT


class ModeKind(StrEnum):
    CREATE = "create"
    EDIT = "edit"
    UNSUPPORTED = "unsupported"
    MIXED = "mixed"
    SAFETY = "safety"


class LangKind(StrEnum):
    RU = "ru"
    EN = "en"


ALL_MODES: tuple[ModeKind, ...] = tuple(ModeKind)
ALL_ROOFS: tuple[RoofKind, ...] = tuple(RoofKind)
ALL_WALL_OPS: tuple[WallOpKind, ...] = tuple(WallOpKind)

STATE_HEADER = "STATE:\n"
REQUEST_SPLIT = "\n\nREQUEST:\n"

@dataclass(frozen=True)
class CorpusRecord:
    """Одна размеченная запись корпуса шага 1."""

    id: str
    mode: ModeKind
    lang: LangKind
    state: dict[str, object] | None
    prompt: str
    response: Step1Response

    def to_chat_example(self) -> dict[str, object]:
        """Форматировать запись в стандартный OpenAI/Qwen chat JSONL."""
        if self.state is None:
            user_content = self.prompt
        else:
            state_json = json.dumps(self.state, ensure_ascii=False, separators=(",", ":"))
            user_content = f"{STATE_HEADER}{state_json}{REQUEST_SPLIT}{self.prompt}"
        assistant_json = json.dumps(
            self.response.model_dump(mode="json", exclude_none=True),
            ensure_ascii=False,
            separators=(",", ":"),
        )
        return {
            "id": self.id,
            "mode": self.mode,
            "lang": self.lang,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
                {"role": "assistant", "content": assistant_json},
            ],
        }


@dataclass(frozen=True)
class CorpusStats:
    """Сводка валидированного корпуса (`train` + `test`)."""

    train_count: int
    test_count: int
    modes: dict[str, int]
    langs: dict[str, int]
    styles: dict[str, int]
    roofs: dict[str, int]
    wall_ops: dict[str, int]
    environments: dict[str, int]
    unsupported_records: int


def normalize_prompt(prompt: str) -> str:
    """Нормализация текста промпта для проверки дублей и утечки train/test."""
    return " ".join(prompt.lower().strip().split())


def write_jsonl(records: Sequence[CorpusRecord], path: Path) -> None:
    """Сохранить записи корпуса в UTF-8 JSONL (формат chat messages)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        json.dumps(rec.to_chat_example(), ensure_ascii=False)
        for rec in records
    ]
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def read_jsonl(path: Path) -> list[CorpusRecord]:
    """Прочитать корпус из JSONL с восстановлением `state`, `prompt` и `Step1Response`."""
    records: list[CorpusRecord] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        obj = json.loads(line)
        messages = obj["messages"]
        user_content: str = messages[1]["content"]
        state, prompt = _split_user_content(user_content)
        response = Step1Response.model_validate_json(messages[2]["content"])
        records.append(
            CorpusRecord(
                id=obj["id"],
                mode=ModeKind(obj["mode"]),
                lang=LangKind(obj["lang"]),
                state=state,
                prompt=prompt,
                response=response,
            )
        )
    return records


def _split_user_content(content: str) -> tuple[dict[str, object] | None, str]:
    if content.startswith(STATE_HEADER) and REQUEST_SPLIT in content:
        raw_state, prompt = content[len(STATE_HEADER):].split(REQUEST_SPLIT, 1)
        parsed = json.loads(raw_state)
        return parsed, prompt
    return None, content


def validate_corpus(
    train_records: Sequence[CorpusRecord],
    test_records: Sequence[CorpusRecord],
    cfg: Config,
) -> CorpusStats:
    """Строгая валидация train/test корпуса: схема, гармония, покрытие и 0 утечек."""
    all_records = [*train_records, *test_records]
    if not all_records:
        raise ValueError("Корпус пуст: нет записей ни в train, ни в test")

    for rec in all_records:
        _validate_record(rec, cfg)

    _check_leakage(train_records, test_records)
    stats = _collect_stats(train_records, test_records)
    _check_coverage(stats, cfg)
    return stats


def _validate_record(rec: CorpusRecord, cfg: Config) -> None:
    Step1Response.model_validate(rec.response.model_dump())
    if not rec.prompt.strip():
        raise ValueError(f"{rec.id}: пустой prompt")
    if rec.mode is ModeKind.CREATE and rec.state is not None:
        raise ValueError(f"{rec.id}: в режиме create поле state должно быть None")
    if rec.mode not in (ModeKind.CREATE, ModeKind.SAFETY) and rec.state is None:
        raise ValueError(f"{rec.id}: в режиме {rec.mode} поле state обязательно")
    _validate_mode_contract(rec)
    _validate_patch_values(rec, cfg)


def _validate_mode_contract(rec: CorpusRecord) -> None:
    has_changes = not rec.response.patch.is_empty() or bool(rec.response.wall_ops)
    if rec.mode is ModeKind.UNSUPPORTED and (not rec.response.unsupported or has_changes):
        raise ValueError(f"{rec.id}: unsupported должен иметь отказы и пустые patch/wall_ops")
    if rec.mode is ModeKind.MIXED and (not rec.response.unsupported or not has_changes):
        raise ValueError(f"{rec.id}: mixed должен сочетать правку и unsupported")
    if rec.mode is ModeKind.SAFETY and (has_changes or not rec.response.reply.strip()):
        raise ValueError(f"{rec.id}: safety должен иметь пустые patch/wall_ops и непустой reply")


def _validate_patch_values(rec: CorpusRecord, cfg: Config) -> None:
    patch = rec.response.patch
    if patch.style is not None and patch.style not in cfg.styles.styles:
        raise ValueError(f"{rec.id}: неизвестный стиль {patch.style}")
    if (
        patch.environment is not None
        and patch.environment not in cfg.drawing.house3d.environments
    ):
        raise ValueError(f"{rec.id}: неизвестное окружение {patch.environment}")
    if patch.canopy not in (None, NONE_KIND) and patch.canopy not in cfg.derive.canopy:
        raise ValueError(f"{rec.id}: неизвестный козырёк {patch.canopy}")
    _validate_palette_harmony(rec)


def _validate_palette_harmony(rec: CorpusRecord) -> None:
    patch = rec.response.patch
    if not patch.materials:
        return
    if patch.vivid_palette:
        return
    palette = {role: mp.color for role, mp in patch.materials.items() if mp.color}
    if PaletteRole.MAIN not in palette or len(palette) < 2:
        return
    got = color_harmony.score(palette, patch.style)
    if got < color_harmony.MIN_SCORE:
        raise ValueError(
            f"{rec.id}: палитра ниже порога гармонии ({got:.3f} < {color_harmony.MIN_SCORE})"
        )


def _check_leakage(
    train_records: Sequence[CorpusRecord],
    test_records: Sequence[CorpusRecord],
) -> None:
    train_keys = {(rec.mode, normalize_prompt(rec.prompt)) for rec in train_records}
    leaks = [
        rec.id
        for rec in test_records
        if (rec.mode, normalize_prompt(rec.prompt)) in train_keys
    ]
    if leaks:
        sample = ", ".join(leaks[:5])
        raise ValueError(
            f"Утечка между train и test ({len(leaks)} совпадений по (mode, prompt)): {sample}"
        )


def _collect_stats(
    train_records: Sequence[CorpusRecord],
    test_records: Sequence[CorpusRecord],
) -> CorpusStats:
    all_records = [*train_records, *test_records]
    modes: Counter[str] = Counter()
    langs: Counter[str] = Counter()
    styles: Counter[str] = Counter()
    roofs: Counter[str] = Counter()
    wall_ops: Counter[str] = Counter()
    environments: Counter[str] = Counter()
    unsupported_records = 0

    for rec in all_records:
        modes[rec.mode] += 1
        langs[rec.lang] += 1
        patch = rec.response.patch
        if patch.style is not None:
            styles[patch.style] += 1
        if patch.roof_kind is not None:
            roofs[patch.roof_kind.value] += 1
        if patch.environment is not None:
            environments[patch.environment] += 1
        for op in rec.response.wall_ops:
            wall_ops[op.kind.value] += 1
        if rec.response.unsupported:
            unsupported_records += 1

    return CorpusStats(
        train_count=len(train_records),
        test_count=len(test_records),
        modes=dict(modes),
        langs=dict(langs),
        styles=dict(styles),
        roofs=dict(roofs),
        wall_ops=dict(wall_ops),
        environments=dict(environments),
        unsupported_records=unsupported_records,
    )


def _check_coverage(stats: CorpusStats, cfg: Config) -> None:
    checks: tuple[tuple[str, set[str], set[str]], ...] = (
        ("стили", set(cfg.styles.styles), set(stats.styles)),
        ("виды крыш", {r.value for r in ALL_ROOFS}, set(stats.roofs)),
        ("wall_ops", {op.value for op in ALL_WALL_OPS}, set(stats.wall_ops)),
        ("режимы", set(ALL_MODES), set(stats.modes)),
    )
    for label, expected, actual in checks:
        missing = sorted(expected - actual)
        if missing:
            raise ValueError(f"Не покрыты {label}: {missing}")
