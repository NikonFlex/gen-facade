"""Красные тесты описи корпуса (gf#679, data: Хранение примеров, Разбиение без утечек)."""

import zipfile

import pytest

from genfacade.datasets import store
from genfacade.schema import Source, Split, WallRun


def _sample(sample, name, split, *, stepped=False, over30=False, no_windows=False, texts=None):
    sheet, facades = sample.sheet, list(sample.sheet.facades)
    if stepped:
        run = WallRun(x0_m=0.0, x1_m=1.0, part=0, floors=1, eaves_m=3.0)
        facades[0] = facades[0].model_copy(update={"runs": [run]})
    if over30:
        side = facades[0].side.model_copy(update={"length_m": 31.0})
        facades[0] = facades[0].model_copy(update={"side": side})
    if no_windows:
        facades = [f.model_copy(update={"elements": []}) for f in facades]
    spec = sheet.spec.model_copy(update={"style": ""})
    sheet = sheet.model_copy(update={"spec": spec, "facades": facades})
    return sample.model_copy(update={"id": name, "source": Source.MANUAL, "split": split,
                                     "sheet": sheet,
                                     "texts": sample.texts if texts is None else texts})


@pytest.fixture
def corpus(tmp_path, sample):
    root = tmp_path / "corpus"
    store.write(_sample(sample, "h1", Split.TRAIN), root)
    store.write(_sample(sample, "h2", Split.TRAIN, stepped=True, over30=True,
                        no_windows=True, texts=[]), root)
    return root


def test_audit_counts_groups_fields_and_is_reproducible(corpus, sample):
    from tools import corpus_audit
    first = corpus_audit.audit(corpus)
    assert corpus_audit.audit(corpus) == first
    row = first["groups"]["manual"]["train"]
    assert (row["houses"], row["walls"]) == (2, 2 * len(sample.sheet.facades))
    assert (row["with_text"], row["stepped"], row["over30"], row["no_windows"]) == (1, 1, 1, 1)
    assert isinstance(row["floors"], dict) and sum(row["floors"].values()) == 2
    manual = first["field_provenance"]["manual"]
    assert manual["style"] == "unknown"
    assert manual["building_type"] == "default"
    assert manual["door"] == "labeled_or_default"
    assert first["leak_errors"] == [] and first["leak_warnings"] == []


def test_audit_reads_zip_and_matches_folder(corpus, tmp_path):
    from tools import corpus_audit
    archive = tmp_path / "release.zip"
    with zipfile.ZipFile(archive, "w") as z:
        for path in sorted(corpus.rglob("*.json")):
            z.write(path, "release/" + path.relative_to(corpus).as_posix())
        z.writestr("release/manual/_manifest.json", "{}")
    assert corpus_audit.audit(archive) == corpus_audit.audit(corpus)


def test_audit_reports_outline_warning_and_test_hash_leak(tmp_path, sample):
    from tools import corpus_audit
    warnings = tmp_path / "warnings"
    train = _sample(sample, "a", Split.TRAIN, texts=[])
    shifted = train.plan.model_copy(update={
        "outline": [(x + 100.0, y + 100.0) for x, y in train.plan.outline]})
    spec = train.sheet.spec.model_copy(update={"plinth_m": train.sheet.spec.plinth_m + 0.1})
    val = train.model_copy(update={"id": "b", "split": Split.VAL, "plan": shifted,
                                   "sheet": train.sheet.model_copy(update={"spec": spec})})
    store.write(train, warnings)
    store.write(val, warnings)
    report = corpus_audit.audit(warnings)
    assert report["leak_warnings"] and not report["leak_errors"]
    errors = tmp_path / "errors"
    test = train.model_copy(update={"id": "b", "split": Split.TEST})
    store.write(train, errors)
    store.write(test, errors)
    assert corpus_audit.audit(errors)["leak_errors"]


def test_audit_refuses_damaged_sample_with_name(tmp_path):
    from tools import corpus_audit
    cases = {"broken": "{", "missing": '{"id": "x", "source": "manual", "split": "train"}'}
    for name, payload in cases.items():
        root = tmp_path / name
        (root / "manual").mkdir(parents=True)
        (root / "manual" / f"{name}.json").write_text(payload)
        with pytest.raises(ValueError, match=name):
            corpus_audit.audit(root)


def test_audit_refuses_empty_folder_and_broken_archive(tmp_path):
    from tools import corpus_audit
    with pytest.raises(ValueError):
        corpus_audit.audit(tmp_path)
    archive = tmp_path / "broken.zip"
    archive.write_bytes(b"not a zip")
    with pytest.raises(ValueError, match="broken"):
        corpus_audit.audit(archive)


def test_audit_cross_source_test_leak_and_duplicate_id_collision(tmp_path, sample):
    from tools import corpus_audit
    test = _sample(sample, "same", Split.TEST)
    train = test.model_copy(update={"source": Source.SYNTHETIC, "split": Split.TRAIN})
    for index, order in enumerate(((test, train), (train, test))):
        root = tmp_path / f"cross-{index}"
        for item in order:
            store.write(item, root)
        assert corpus_audit.audit(root)["leak_errors"]
    duplicate = _sample(sample, "dup", Split.TRAIN)
    root = tmp_path / "collision"
    (root / "manual").mkdir(parents=True)
    for name in ("a.json", "b.json"):
        (root / "manual" / name).write_text(duplicate.model_dump_json())
    with pytest.raises(ValueError):
        corpus_audit.audit(root)


def test_audit_provenance_follows_actual_fields(tmp_path, sample):
    from tools import corpus_audit
    manual = _sample(sample, "manual", Split.TRAIN)
    spec = manual.sheet.spec.model_copy(update={"style": "modern"})
    manual = manual.model_copy(update={"sheet": manual.sheet.model_copy(update={"spec": spec})})
    bn = _sample(sample, "bn", Split.TRAIN).model_copy(update={"source": Source.BUILDINGNET})
    materials = [m.model_copy(update={"kind": "plaster"}) for m in bn.sheet.spec.materials]
    bn_spec = bn.sheet.spec.model_copy(update={"style": "", "materials": materials})
    bn = bn.model_copy(update={"sheet": bn.sheet.model_copy(update={"spec": bn_spec})})
    root = tmp_path / "provenance"
    store.write(manual, root)
    store.write(bn, root)
    provenance = corpus_audit.audit(root)["field_provenance"]
    assert provenance["manual"]["style"] != "unknown"
    assert provenance["buildingnet"]["floors"] == "extracted"
    for field in ("building_type", "roof", "materials", "door"):
        assert provenance["buildingnet"][field] == "default"
