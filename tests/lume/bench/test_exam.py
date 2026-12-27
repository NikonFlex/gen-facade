"""Открытие тестовой выборки фиксируется раньше первого чтения."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

import pytest
from pydantic import ValidationError

from lume.contracts import make_rng
from lume.data import ExamPermit, Purpose, Record, SourcePin, Split, load_records, synthesize_case
from lume.metrics_core import total_flux_ulx


def _sealed(digest: str):
    from lume.bench import exam

    draft = exam.TestSplitExam(protocol_id="blind-v1", source_sha256=digest, split=Split.TEST)
    return exam.advance_test_exam(draft, exam.ExamEvent.SEAL)


def test_exam_uses_one_pinned_read_even_after_restore(tmp_path: Path) -> None:
    from lume.bench import exam

    data = synthesize_case(897, make_rng(897), total_flux_ulx).inputs
    payload = data.model_dump_json().encode()
    digest = sha256(payload).hexdigest()
    pin = SourcePin(source_id="cottages", version="v1", body_sha256=digest)
    reads = []

    def read(locked):
        assert locked.state is exam.ExamState.OPEN and locked.source_sha256 == digest
        assert (tmp_path / locked.protocol_hash).is_file()
        reads.append(locked.protocol_hash)
        row = Record(Split.TEST, pin, lambda: payload)
        return load_records([row], Purpose.EXAM, ExamPermit(pin=pin))

    sealed = _sealed(digest)
    done, rows = exam.run_test_exam(sealed, tmp_path, read)
    assert done.state is exam.ExamState.COMPLETE and rows[0].inputs == data
    assert len(done.protocol_hash) == 64
    restored = exam.TestSplitExam.model_validate_json(sealed.model_dump_json())
    with pytest.raises(FileExistsError):
        exam.run_test_exam(restored, tmp_path, read)
    assert reads == [sealed.protocol_hash]


def test_atomic_claim_prevents_parallel_read(tmp_path: Path) -> None:
    from lume.bench import exam

    sealed = _sealed("a" * 64)
    reads = []

    def attempt(_):
        try:
            exam.run_test_exam(sealed, tmp_path, lambda claim: reads.append(claim))
        except FileExistsError:
            return False
        return True

    with ThreadPoolExecutor(4) as pool:
        assert sum(pool.map(attempt, range(8))) == len(reads) == 1


def test_read_failure_consumes_protocol(tmp_path: Path) -> None:
    from lume.bench import exam

    def broken(_):
        raise OSError("read failed")

    sealed = _sealed("b" * 64)
    with pytest.raises(exam.ExamFailed) as err:
        exam.run_test_exam(sealed, tmp_path, broken)
    assert isinstance(err.value.__cause__, OSError)
    failed = err.value.exam
    assert failed.state is exam.ExamState.FAILED
    assert failed.refusal is exam.RefusalCode.READ_FAILED
    with pytest.raises(FileExistsError):
        exam.run_test_exam(sealed, tmp_path, broken)


def test_protocol_is_immutable_and_transition_table_is_closed(tmp_path: Path) -> None:
    from lume.bench import exam

    sealed = _sealed("0" * 64)
    with pytest.raises(ValidationError):
        sealed.protocol_id = "renamed"
    for extra in [{"extra": 0}, {"split": Split.VAL}, {"source_sha256": "bad"}]:
        with pytest.raises(ValidationError):
            exam.TestSplitExam.model_validate(sealed.model_dump() | extra)
    advance = exam.advance_test_exam
    event = exam.ExamEvent
    with pytest.raises(ValueError):
        advance(sealed, event.COMPLETE)
    with pytest.raises(ValueError):
        advance(sealed, event.OPEN)
    opened = advance(sealed, event.OPEN, tmp_path)
    with pytest.raises(ValueError):
        advance(opened, event.OPEN, tmp_path)
    with pytest.raises(ValueError):
        advance(advance(opened, event.COMPLETE), event.OPEN, tmp_path)
