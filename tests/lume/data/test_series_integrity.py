"""Атомарность экспорта, повтор пар и проверка манифеста после записи."""

import json
from pathlib import Path

import pytest

from lume import data


def _balanced(**kwargs):
    from lume.data.sampling import Mode, SeriesConfig

    return SeriesConfig(mode=Mode.BALANCED, count=1, **kwargs)


def test_styles_require_experimental_mode():
    from lume.data.sampling import Mode, Sampler

    with pytest.raises(ValueError, match="Пара стилей"):
        _balanced(styles=(1, 5))
    broken = _balanced().model_copy(update=dict(mode=Mode.EXPERIMENTAL))
    with pytest.raises(ValueError, match="Нет стилей"):
        Sampler(broken, 2).group(0, 0)


def test_missing_door_classification_aborts_export(tmp_path, monkeypatch):
    from lume.data.series import export_series

    original = data.house_layout

    def incomplete(*args):
        plan, spec, graph, yard, _ = original(*args)
        return plan, spec, graph, yard, {}

    monkeypatch.setattr(data, "house_layout", incomplete)
    with pytest.raises(ValueError, match="Нет входа или окон"):
        export_series(_balanced(), 8, tmp_path / "broken")
    assert not list(tmp_path.iterdir())


def test_experimental_pair_requires_same_walls(tmp_path, monkeypatch):
    from lume.data.sampling import Mode, Sampler, SeriesConfig
    from lume.data.series import export_series

    config = SeriesConfig(mode=Mode.EXPERIMENTAL, styles=(1, 5), count=2)
    original = Sampler.group

    def changed(*args):
        a, b = original(*args)
        return a, b.model_copy(update=dict(compact=data.CompactSize(width_m=5, depth_m=5)))

    monkeypatch.setattr(Sampler, "group", changed)
    with pytest.raises(ValueError, match="Разные стены"):
        export_series(config, 7, tmp_path / "pair")
    assert not list(tmp_path.iterdir())


def test_memory_failure_retries_entire_pair(tmp_path):
    from lume.data.sampling import Mode, SeriesConfig
    from lume.data.series import export_series, training_records
    from lume.data.study import read_layouts

    seen = []

    def prepare(records):
        (layout,) = read_layouts(records, training_only=True)
        seen.append(layout.seed)
        if len(seen) == 2:
            raise MemoryError("Лимит подготовки")

    config = SeriesConfig(
        mode=Mode.EXPERIMENTAL, styles=(1, 5), count=2, verify_training=True, attempts=2
    )
    output = tmp_path / "pair"
    with pytest.raises(ValueError, match="prepare"):
        export_series(config, 2, output)
    report = export_series(config, 2, output, prepare=prepare)
    assert report["memory_rejections"] == 1
    assert len(seen) == 4 and seen[0] == seen[1] != seen[2] == seen[3]
    for style in (1, 5):
        (item,) = read_layouts(training_records(output, style=style), training_only=True)
        assert item.seed == seen[2] and item.spec.style_profile_id == style


@pytest.fixture
def exported(tmp_path):
    from lume.data.series import export_series

    output = tmp_path / "training"
    export_series(_balanced(), 5, output)
    return output


def test_manifest_rejects_missing_keys_and_wrong_count(exported):
    from lume.data.series import training_records

    with pytest.raises(ValueError, match="Выбор ветви"):
        training_records(exported, style=1)
    report = exported / "report.json"
    manifest = json.loads(report.read_bytes())
    manifest["result"]["config"]["count"] = 2
    report.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="Неполный набор"):
        training_records(exported)
    del manifest["result"]["sha256"]
    report.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="Повреждён манифест"):
        training_records(exported)


def test_changed_layout_after_manifest_validation(exported, monkeypatch):
    from lume.data.series import training_records

    path = exported / "layouts.jsonl"
    original = Path.read_bytes

    def changed(file):
        body = original(file)
        return body + b" " if file == path else body

    monkeypatch.setattr(Path, "read_bytes", changed)
    with pytest.raises(ValueError, match="сумма раскладок"):
        training_records(exported)
