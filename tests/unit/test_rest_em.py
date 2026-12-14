"""ReST-EM (gf#269): отбор лучших ответов модели шага 4 для дообучения.

Один сквозной тест на синтетических домах и подменённом сэмплере — без GPU и чекпойнта.
Модуля ещё нет: ленивый импорт падает с маркером `invalid candidates not filtered`;
тот же маркер стоит в проверке, что брак отсеян валидатором.

Контракт модуля, который проверяет этот тест:

    houses(source, split, cfg) -> dict[str, Sample]      дома источника и части; не TRAIN — отказ
    reference(ref_source, cfg, without=None) -> стены     эталон realism, кроме дома without
    run(source, cfg, out, *, sampler, keep_share,
        samples_per_house, ref_source=None) -> Round     круг отбора, запись в out/<source>
    Round.total_candidates / valid / selected / good_share
    tools.rest_em.main(argv, *, cfg=None, sampler=None) -> int

Сэмплер получает уже `tokens.given_sides` дома в режиме и отдаёт
`Answer | TokenError` — пачка со срывом не валит круг.
"""

import importlib
import json
from collections import Counter
from pathlib import Path

import pytest
from test_corpus import _sequences

from genfacade import validate
from genfacade.datasets import store
from genfacade.metrics import realism
from genfacade.models import stub
from genfacade.schema import ElementClass, Mode, OpeningKind, Source, Split
from genfacade.train import corpus, tokens
from genfacade.train.tokens import Answer, TokenError

MARKER = "invalid candidates not filtered"


def _module():
    """Модуль отбора; пока его нет — падаем объявленным маркером, а не голым ImportError."""
    try:
        return importlib.import_module("genfacade.train.rest_em")
    except ModuleNotFoundError as exc:
        pytest.fail(f"{MARKER}: genfacade/train/rest_em.py не реализован ({exc})")


def _tool():
    """CLI tools/rest_em.py — тоже лениво: его импорт тянет несуществующий модуль."""
    try:
        return importlib.import_module("tools.rest_em")
    except ModuleNotFoundError as exc:
        pytest.fail(f"{MARKER}: tools/rest_em.py не реализован ({exc})")


def _write(sample, cfg, source, rows):
    """Примеры в хранилище: (имя, часть) с листом и планом образца."""
    for name, split in rows:
        store.write(sample.model_copy(update={"id": name, "source": source, "split": split}),
                    cfg.data.paths.samples_dir)


def _good(sheet, mode):
    """Годный ответ стаба на заданные стороны — так модели и отвечают."""
    return stub.layout_all(sheet, stub.LayoutContext(sheet.spec, mode, ""))


def _shorter(sheet):
    """Годный, но менее правдоподобный ответ: окна вдвое ниже (валидатор его пропускает)."""
    def shrink(element):
        return element.model_copy(update={"h_m": element.h_m * 0.5}) if (
            element.cls is ElementClass.WINDOW) else element

    facades = [facade.model_copy(update={"elements": [shrink(e) for e in facade.elements]})
               for facade in sheet.facades]
    return sheet.model_copy(update={"facades": facades})


def _without_door(sheet):
    """Брак по валидатору: проём плана (вход) пропал с первой стены."""
    front, *rest = sheet.facades
    kept = [e for e in front.elements if e.cls is not ElementClass.DOOR]
    return sheet.model_copy(update={"facades": [
        front.model_copy(update={"elements": kept}), *rest]})


class Recorder:
    """Сэмплер: годный, хуже по house_score, брак и срыв — на каждый (дом, режим)."""

    def __init__(self):
        self.calls = []

    def __call__(self, sheet, mode, n):
        self.calls.append((mode, sheet))
        good = _good(sheet, mode)
        made = [Answer([], good), Answer([], _shorter(good)), Answer([], _without_door(good)),
                TokenError("последовательность оборвалась", ["<answer>"], wall=0)]
        return (made * ((n + len(made) - 1) // len(made)))[:n]


def _samples(folder: Path) -> list[str]:
    """Имена примеров на диске: служебные файлы с «_» — не примеры."""
    return sorted(p.stem for p in folder.glob("*.json") if not p.name.startswith("_"))


def _parsed(name: str) -> tuple[str, Mode, int]:
    """Имя отобранного ответа: <дом>__<режим>__<номер>."""
    house, mode, rank = name.rsplit("__", 2)
    return house, Mode(mode), int(rank)


def _snapshot(folder: Path) -> dict[str, bytes]:
    return {str(p.relative_to(folder)): p.read_bytes()
            for p in folder.rglob("*") if p.is_file()}


def _refused(rest_em, cfg, out, sampler):
    """Запись вне разрешённого места — отказ до правки файлов входа."""
    before = _snapshot(cfg.data.paths.samples_dir)
    with pytest.raises(ValueError):
        rest_em.run(Source.SYNTHETIC, cfg, out, sampler=sampler, keep_share=0.5,
                    samples_per_house=1, ref_source=Source.SYNTHETIC)
    assert _snapshot(cfg.data.paths.samples_dir) == before


def _check_calls(recorder: Recorder):
    """Сэмплер обошёл оба режима и получил стороны, заданные именно этому режиму."""
    assert {mode for mode, _ in recorder.calls} == set(Mode)
    for mode, sheet in recorder.calls:
        kinds = [o.kind for f in sheet.facades for o in f.side.openings]
        assert OpeningKind.ENTRANCE in kinds or OpeningKind.DOOR in kinds
        if mode is Mode.BLIND:
            assert OpeningKind.WINDOW not in kinds
        else:
            assert OpeningKind.WINDOW in kinds


def _check_split(rest_em, cfg, sample, at):
    """Часть TRAIN и эталон: смешанное хранилище фильтруется, TEST и пустой TRAIN — отказ."""
    walls = len(sample.sheet.facades)
    loaded = rest_em.houses(Source.SYNTHETIC, Split.TRAIN, cfg)
    assert sorted(loaded) == ["h0", "h1", "h2"]
    assert len(rest_em.reference(Source.SYNTHETIC, cfg)) == 3 * walls
    assert len(rest_em.reference(Source.SYNTHETIC, cfg, without="h1")) == 2 * walls
    with pytest.raises(ValueError):
        rest_em.houses(Source.SYNTHETIC, Split.TEST, cfg)
    empty = at("empty")
    _write(sample, empty, Source.MANUAL, [("only_val", Split.VAL)])
    with pytest.raises(ValueError):
        rest_em.houses(Source.MANUAL, Split.TRAIN, empty)
    with pytest.raises(ValueError):
        rest_em.run(Source.MANUAL, empty, at("empty-out").data.paths.samples_dir,
                    sampler=Recorder(), keep_share=1.0, samples_per_house=1)


def _check_saved(names: list[str], sample_modes: dict[str, str]):
    """Сохранены уникальные ответы обоих режимов; VAL и TEST в круг не попали."""
    parsed = [_parsed(name) for name in names]
    assert len(names) == len(set(names))
    assert {mode for _, mode, _ in parsed} == set(Mode)
    assert {house for house, _, _ in parsed} == {"h0", "h1", "h2"}
    assert set(sample_modes) == set(names)
    assert {Mode(value) for value in sample_modes.values()} == set(Mode)
    assert not {"v0", "t0"} & {house for house, _, _ in parsed}


def _check_selected(rest_em, cfg, names, root):
    """Отобраны годные ответы с высокой оценкой, а не годный, но худший по house_score."""
    score = cfg.metrics.realism.house_score
    for name in names:
        sample = store.read(root, Source.SYNTHETIC, name)
        assert sample.source is Source.SYNTHETIC and sample.split is Split.TRAIN
        assert not validate.errors(validate.validate(sample.sheet, cfg.checks)), MARKER
        house, _, _ = _parsed(name)
        ref = rest_em.reference(Source.SYNTHETIC, cfg, without=house)
        got = realism.house_scores(realism.walls([sample.sheet], cfg.metrics.realism), ref,
                                   cfg.metrics.realism)[score]
        assert got is not None and got > 0.5
        assert all(e.h_m > 1.5 for f in sample.sheet.facades for e in f.elements
                   if e.cls is ElementClass.WINDOW)


def _check_sequences(root, cfg, sample_modes):
    """Корпус по сохранённым ответам: по одной последовательности на ответ, в его режиме."""
    paths = cfg.data.paths.model_copy(update={"samples_dir": root})
    rows = _sequences(cfg.model_copy(update={"data": cfg.data.model_copy(update={"paths": paths})}))
    assert len(rows) == len(sample_modes)
    for name, split, mode, got in rows:
        want = Mode(sample_modes[name])
        sample = store.read(root, Source.SYNTHETIC, name)
        assert split is Split.TRAIN and mode is want
        assert got == tokens.encode(sample.sheet, want, cfg)


def _check_out_refusals(rest_em, cfg, at, tmp_path):
    """--out не заходит в каталог входа (в том числе ссылкой) и не трогает чужие файлы."""
    _refused(rest_em, cfg, cfg.data.paths.samples_dir, Recorder())
    _refused(rest_em, cfg, cfg.data.paths.samples_dir / Source.SYNTHETIC, Recorder())
    alias = tmp_path / "store-alias"
    alias.symlink_to(cfg.data.paths.samples_dir, target_is_directory=True)
    _refused(rest_em, cfg, alias, Recorder())
    foreign = at("foreign").data.paths.samples_dir
    foreign.mkdir(parents=True)
    (foreign / "keep.txt").write_text("чужой файл")
    _refused(rest_em, cfg, foreign, Recorder())
    assert (foreign / "keep.txt").read_text() == "чужой файл"


def _check_default_reference(rest_em, sample, at):
    """ref_source по умолчанию — из настроек модели, а не из входа."""
    cfg = at("default")
    _write(sample, cfg, Source.SYNTHETIC, [("d0", Split.TRAIN)])
    _write(sample, cfg, cfg.models.layout.reference.source,
           [("r0", Split.TRAIN), ("r1", Split.TRAIN)])
    out = at("default-out").data.paths.samples_dir
    found = rest_em.run(Source.SYNTHETIC, cfg, out, sampler=Recorder(),
                        keep_share=1.0, samples_per_house=1)
    assert found.selected == 1


def _check_cli(tool, cfg, at, tmp_path):
    """Сквозной CLI с подменённым сэмплером и отказ без чекпойнта."""
    out = at("cli").data.paths.samples_dir
    code = tool.main(["--source", Source.SYNTHETIC.value, "--keep-share", "0.5",
                      "--samples-per-house", "4", "--out", str(out),
                      "--ref-source", Source.SYNTHETIC.value],
                     cfg=cfg, sampler=Recorder())
    assert code == 0
    assert len(_samples(out / Source.SYNTHETIC)) == 6
    no_checkpoint = at("no-checkpoint").data.paths.samples_dir
    with pytest.raises(SystemExit, match="чекпойнт"):
        tool.main(["--source", Source.SYNTHETIC.value, "--keep-share", "0.5",
                   "--samples-per-house", "1", "--out", str(no_checkpoint),
                   "--ref-source", Source.SYNTHETIC.value,
                   "--checkpoint", str(tmp_path / "missing.pt")], cfg=cfg)


@pytest.mark.slow
def test_rest_em_end_to_end(at, sample, tmp_path):
    """Круг ReST-EM: брак отсеян, лучшие отобраны, TEST не просочился, запись безопасна."""
    rest_em = _module()
    tool = _tool()
    cfg = at("store")
    _write(sample, cfg, Source.SYNTHETIC,
           [("h0", Split.TRAIN), ("h1", Split.TRAIN), ("h2", Split.TRAIN),
            ("v0", Split.VAL), ("t0", Split.TEST)])
    _check_split(rest_em, cfg, sample, at)

    cfg_out = at("rest")
    out = cfg_out.data.paths.samples_dir
    entire = Recorder()
    stats_all = rest_em.run(Source.SYNTHETIC, cfg, out, sampler=entire, keep_share=1.0,
                            samples_per_house=4, ref_source=Source.SYNTHETIC)
    assert (stats_all.total_candidates, stats_all.valid, stats_all.selected) == (24, 12, 12)
    assert stats_all.good_share == pytest.approx(0.5)
    _check_calls(entire)
    assert len(_samples(out / Source.SYNTHETIC)) == 12

    half = Recorder()
    stats = rest_em.run(Source.SYNTHETIC, cfg, out, sampler=half, keep_share=0.5,
                        samples_per_house=4, ref_source=Source.SYNTHETIC)
    assert stats.total_candidates == 24
    assert stats.valid == 12, MARKER
    assert stats.selected == 6
    assert stats.good_share == pytest.approx(0.5)
    folder = out / Source.SYNTHETIC
    names = _samples(folder)
    assert len(names) == 6 and not list(folder.glob("*.part"))
    sample_modes = json.loads((folder / store.MANIFEST).read_text())["rest_em"]["sample_modes"]
    _check_saved(names, sample_modes)
    _check_selected(rest_em, cfg, names, out)

    again = rest_em.run(Source.SYNTHETIC, cfg, out, sampler=Recorder(), keep_share=0.5,
                        samples_per_house=4, ref_source=Source.SYNTHETIC)
    assert again.selected == 6 and _samples(folder) == names

    corpus_manifest = json.loads(corpus.build(Source.SYNTHETIC, cfg_out).read_text())
    assert corpus_manifest["sequences"] == len(names)
    counts = Counter(Mode(value) for value in sample_modes.values())
    assert {Mode(key): value for key, value in corpus_manifest["by_mode"].items()} == counts
    _check_sequences(out, cfg_out, sample_modes)

    _check_out_refusals(rest_em, cfg, at, tmp_path)
    _check_default_reference(rest_em, sample, at)
    _check_cli(tool, cfg, at, tmp_path)


def test_train_only_snap_and_density(at, sample, monkeypatch):
    from genfacade import snap
    from genfacade.metrics import blind_density

    rest_em = _module()
    cfg = at("train")
    _write(sample, cfg, Source.SYNTHETIC, [("a", Split.TRAIN), ("b", Split.TRAIN),
                                         ("c", Split.VAL), ("d", Split.TEST)])
    with pytest.raises(ValueError):
        rest_em.houses(Source.SYNTHETIC, Split.VAL, cfg)
    calls = []

    def snapped(sheet, checks):
        calls.append("snap")
        return snap.snap(sheet, checks)

    def bonus(sheet, target):
        calls.append("bonus")
        return 1.0

    monkeypatch.setattr(rest_em, "snap", snapped)
    monkeypatch.setattr(blind_density, "house_density_score", bonus)
    rest_em.run(Source.SYNTHETIC, cfg, at("out").data.paths.samples_dir,
                sampler=Recorder(), keep_share=1, samples_per_house=1, ref_source=Source.SYNTHETIC)
    assert Counter(calls) == {"snap": 4, "bonus": 2}


def test_rest_em_command(tmp_path):
    from genfacade import cli

    with pytest.raises(SystemExit, match="чекпойнт"):
        cli.main(["rest-em", "--source", Source.MANUAL, "--out", str(tmp_path),
                  "--checkpoint", str(tmp_path / "absent")])
