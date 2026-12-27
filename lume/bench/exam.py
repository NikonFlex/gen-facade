"""Однократный экзамен на замороженном протоколе в общем каталоге реестра."""

from collections.abc import Callable
from enum import StrEnum
from hashlib import sha256
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class ExamState(StrEnum):
    DRAFT = "draft"
    SEALED = "sealed"
    OPEN = "open"
    COMPLETE = "complete"
    FAILED = "failed"


class ExamEvent(StrEnum):
    SEAL = "seal"
    OPEN = "open"
    COMPLETE = "complete"
    FAIL = "fail"


class RefusalCode(StrEnum):
    READ_FAILED = "read_failed"


class ExamSplit(StrEnum):
    """Только сериализуемая метка из внешнего протокола данных."""

    TEST = "test"


TRANSITIONS = {
    (ExamState.DRAFT, ExamEvent.SEAL): ExamState.SEALED,
    (ExamState.SEALED, ExamEvent.OPEN): ExamState.OPEN,
    (ExamState.OPEN, ExamEvent.COMPLETE): ExamState.COMPLETE,
    (ExamState.OPEN, ExamEvent.FAIL): ExamState.FAILED,
}


class TestSplitExam(BaseModel):
    """ID протокола фиксирует метод, критерий отказа и выборку до первого чтения."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    protocol_id: str = Field(pattern=r"^\S+$")
    source_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    split: ExamSplit = ExamSplit.TEST
    state: ExamState = ExamState.DRAFT
    refusal: RefusalCode | None = None

    @property
    def protocol_hash(self) -> str:
        # Смена источника под тем же ID не даёт второй попытки.
        return sha256(f"{self.split}\0{self.protocol_id}".encode()).hexdigest()


class ExamFailed(RuntimeError):
    def __init__(self, exam: TestSplitExam):
        super().__init__(exam.refusal)
        self.exam = exam


def advance_test_exam(
    exam: TestSplitExam, event: ExamEvent, registry: Path | None = None
) -> TestSplitExam:
    """Создание с O_EXCL — точка открытия. Пустая после аварии запись тоже занята."""
    key = exam.state, event
    if key not in TRANSITIONS:
        raise ValueError(f"Недопустимый переход {key}")
    state = TRANSITIONS[key]
    refusal = RefusalCode.READ_FAILED if state is ExamState.FAILED else None
    updated = exam.model_copy(update={"state": state, "refusal": refusal})
    if state is ExamState.OPEN:
        if registry is None:
            raise ValueError("Для открытия TEST нужен общий реестр")
        with (registry / exam.protocol_hash).open("x", encoding="utf-8") as record:
            record.write(updated.model_dump_json())
    return updated


def run_test_exam[T](
    sealed: TestSplitExam, registry: Path, read: Callable[[TestSplitExam], T]
) -> tuple[TestSplitExam, T]:
    """Адаптер читает данные с проверкой source_sha256 только после записи в реестр."""
    opened = advance_test_exam(sealed, ExamEvent.OPEN, registry)
    try:
        result = read(opened)
    except Exception as error:
        raise ExamFailed(advance_test_exam(opened, ExamEvent.FAIL)) from error
    return advance_test_exam(opened, ExamEvent.COMPLETE), result
