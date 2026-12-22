import json
import random
from pathlib import Path

import pytest

from tools.hybrid.gf7 import prepare


def _write_valid_tsv(path: Path) -> None:
    lines = ["house\tlight\tprivacy\tgarden"]
    for i in range(1, 13):
        house = f"h{i:02d}"
        lines.append(f"{house}\tсвет {house}\tприватность {house}\tсад {house}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_prepare_builds_shuffled_jobs_and_gold(tmp_path: Path) -> None:
    tsv = tmp_path / "requests.tsv"
    out = tmp_path / "out"
    _write_valid_tsv(tsv)

    prepare.run(tsv, out)

    jobs = json.loads((out / "jobs.json").read_text(encoding="utf-8"))
    gold = json.loads((out / "gold.json").read_text(encoding="utf-8"))
    assert len(jobs) == 36
    assert len(gold) == 36
    assert [j["id"] for j in jobs] == [f"j{i:02d}" for i in range(1, 37)]
    assert list(gold.keys()) == [f"j{i:02d}" for i in range(1, 37)]

    expected = [
        (f"h{i:02d}", goal, f"{label} h{i:02d}")
        for i in range(1, 13)
        for goal, label in (("light", "свет"), ("privacy", "приватность"), ("garden", "сад"))
    ]
    random.Random(782).shuffle(expected)  # noqa: S311
    for idx, (house, goal, text) in enumerate(expected, start=1):
        jid = f"j{idx:02d}"
        assert jobs[idx - 1] == {"id": jid, "text": text, "house": house}
        assert gold[jid] == goal


def test_prepare_refuses_overwrite(tmp_path: Path) -> None:
    tsv = tmp_path / "requests.tsv"
    out = tmp_path / "out"
    _write_valid_tsv(tsv)
    prepare.run(tsv, out)
    with pytest.raises(FileExistsError):
        prepare.run(tsv, out)


def test_prepare_validates_tsv_strictly(tmp_path: Path) -> None:
    tsv = tmp_path / "requests.tsv"
    out = tmp_path / "out"

    # Bad header
    tsv.write_text("house\tlight\tprivacy\twrong\n", encoding="utf-8")
    with pytest.raises(ValueError, match="header"):
        prepare.load_requests(tsv)

    # Wrong row count
    lines = ["house\tlight\tprivacy\tgarden", "h01\ta\tb\tc"]
    tsv.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="12"):
        prepare.load_requests(tsv)

    # Duplicate text
    _write_valid_tsv(tsv)
    text = tsv.read_text(encoding="utf-8").replace("свет h02", "свет h01")
    tsv.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        prepare.load_requests(tsv)

    # Empty cell
    _write_valid_tsv(tsv)
    text = tsv.read_text(encoding="utf-8").replace("свет h03", "   ")
    tsv.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="empty"):
        prepare.load_requests(tsv)

    # Output dir not created on validation failure
    assert not out.exists()


def test_prepare_real_requests_tsv(tmp_path: Path) -> None:
    out = tmp_path / "out"
    prepare.run(Path("docs/hybrid/gf7/requests.tsv"), out)
    jobs = json.loads((out / "jobs.json").read_text(encoding="utf-8"))
    gold = json.loads((out / "gold.json").read_text(encoding="utf-8"))
    assert len(jobs) == 36
    assert {j["house"] for j in jobs} == {f"h{i:02d}" for i in range(1, 13)}
    assert {g for g in gold.values()} == {"light", "privacy", "garden"}
    assert sum(1 for g in gold.values() if g == "light") == 12
    assert sum(1 for g in gold.values() if g == "privacy") == 12
    assert sum(1 for g in gold.values() if g == "garden") == 12
