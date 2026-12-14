"""Корпус для обучения: дома источника → номера токенов одним файлом (gf#73)."""

import json

import numpy
import pytest

from genfacade import cli, parts
from genfacade.datasets import store
from genfacade.datasets.synthetic import batch
from genfacade.schema import Mode, Source, Split
from genfacade.train import corpus, tokens

HOUSES = 6


@pytest.fixture
def built(at):
    """Настройки и собранные синтетические дома; половина — в val, чтобы были обе части."""
    cfg = at("data", "[build]\nval_share = 0.5\n[spec.composite]\npart_p = 0.0\n")
    batch.run(range(HOUSES), cfg)
    return cfg


def _folder(cfg):
    return cfg.data.paths.samples_dir / Source.SYNTHETIC


def _sequences(cfg) -> list[tuple[str, str, str, list[str]]]:
    """Корпус с диска, как его прочтёт обучение: дом, часть, режим, токены словами."""
    data = numpy.load(_folder(cfg) / corpus.ARRAYS)
    words, starts = data["vocabulary"], [0, *data["ends"][:-1]]
    return [(str(data["sample"][i]), corpus.SPLITS[data["split"][i]],
             corpus.MODES[data["mode"][i]], [str(w) for w in words[data["ids"][a:b]]])
            for i, (a, b) in enumerate(zip(starts, data["ends"], strict=True))]


def test_every_house_is_written_in_every_mode(built):
    manifest = json.loads(corpus.build(Source.SYNTHETIC, built).read_text())
    root, rows = built.data.paths.samples_dir, _sequences(built)
    expected = []
    for name in store.ids(root, Source.SYNTHETIC):
        sample = store.read(root, Source.SYNTHETIC, name)
        expected += [(name, sample.split, mode, tokens.encode(sample.sheet, mode, built))
                     for mode in Mode]
    assert rows == expected
    assert {r[1] for r in rows} == {Split.TRAIN, Split.VAL}
    lengths = sorted(len(r[3]) for r in rows)
    assert (manifest["houses"], manifest["sequences"]) == (HOUSES, HOUSES * len(Mode))
    assert manifest["tokens"] == sum(lengths)
    assert manifest["length"] == {"min": lengths[0], "median": lengths[len(lengths) // 2],
                                  "max": lengths[-1]}
    assert manifest["by_mode"] == {mode: HOUSES for mode in Mode}
    assert sum(manifest["by_split"].values()) == len(rows)
    assert manifest["vocabulary"] == len(tokens.vocabulary(built))
    assert manifest["skipped"] == {}


def test_house_that_is_not_written_is_skipped_in_both_modes(built):
    """Дом со стилем не из словаря в корпус не идёт, а в описи видно, какой и почему."""
    root, bad = built.data.paths.samples_dir, store.ids(built.data.paths.samples_dir,
                                                         Source.SYNTHETIC)[2]
    sample = store.read(root, Source.SYNTHETIC, bad)
    spec = sample.sheet.spec.model_copy(update={"style": "gothic"})
    store.write(sample.model_copy(update={"sheet": sample.sheet.model_copy(
        update={"spec": spec})}), root)
    manifest = json.loads(corpus.build(Source.SYNTHETIC, built).read_text())
    assert list(manifest["skipped"]) == [bad] and "gothic" in manifest["skipped"][bad]
    assert manifest["houses"] == HOUSES - 1
    assert bad not in {r[0] for r in _sequences(built)}


def test_source_without_houses_is_refused(at):
    cfg = at("empty")
    _folder(cfg).mkdir(parents=True)
    with pytest.raises(corpus.CorpusError, match="нет домов"):
        corpus.build(Source.SYNTHETIC, cfg)


def test_tokens_command_writes_the_corpus(tmp_path, capsys):
    (tmp_path / "data.toml").write_text(f'[paths]\nsamples_dir = "{tmp_path / "samples"}"\n')
    (tmp_path / "synthetic.toml").write_text("[spec.composite]\npart_p = 0.0\n")  # без ступеней
    cli.main(["-c", str(tmp_path), "synth", "-n", "3"])
    capsys.readouterr()
    cli.main(["-c", str(tmp_path), "tokens"])
    manifest = json.loads(open(capsys.readouterr().out.strip()).read())
    assert manifest["houses"] == 3 and manifest["source"] == Source.SYNTHETIC
    (tmp_path / "data.toml").write_text(f'[paths]\nsamples_dir = "{tmp_path / "none"}"\n')
    with pytest.raises(SystemExit, match="корпус не собран"):
        cli.main(["-c", str(tmp_path), "tokens"])


@pytest.mark.slow
def test_stepped_houses_are_encoded_by_parts_and_pass_guard(at):
    """Ступенчатые дома синтетики (gf#466) кодируются по частям (`parts.records`), не
    отбрасываются и проходят страж модели в обоих режимах с 0 отказов; `evaluate.cases` и
    `llm.Pool.load` разрешают их записи по частям."""
    from genfacade import llm
    from genfacade.datasets.synthetic import build
    from genfacade.train import constraints

    cfg = at("data", "[spec.composite]\npart_p = 1.0\n")
    batch.run(range(6), cfg)
    root = cfg.data.paths.samples_dir
    samples = [store.read(root, Source.SYNTHETIC, n) for n in store.ids(root, Source.SYNTHETIC)]
    stepped = [s for s in samples if parts.stepped(s.sheet)]
    assert stepped, "среди seed 0–5 должен быть ступенчатый дом"

    manifest = json.loads(corpus.build(Source.SYNTHETIC, cfg).read_text())
    assert manifest["skipped"] == {}
    assert manifest["houses"] == len(samples)

    expected_keys = {rec for s in samples for rec, _ in parts.records(s.id, s.sheet)}
    rows = _sequences(cfg)
    assert {r[0] for r in rows} == expected_keys
    assert any(parts.PART_SEP in k for k in expected_keys)

    words = tokens.vocabulary(cfg)
    vocab = constraints.Vocab(words)
    number = {w: i for i, w in enumerate(words)}
    for s in stepped:
        for rec, unit in parts.records(s.id, s.sheet):
            assert parts.house_of(rec) == s.id
            assert parts.unit_of(rec, s.sheet) == unit
            for mode in Mode:
                bare = tokens.bare(tokens.given_sides(unit, mode))
                g = constraints.guard(bare, mode, vocab, cfg)
                for word in tokens.answer(unit, mode, cfg)[1:]:
                    assert number[word] not in set(g.banned()), (rec, mode, word)
                    g.step(number[word])

    pool = llm.Pool.load(cfg)
    assert pool.shots and all(not parts.stepped(sh.sheet) for sh in pool.shots)
    assert len(llm.units(stepped[0].sheet)) == len(parts.split(stepped[0].sheet))
    assert not build._crowded_step(stepped[0].sheet, 0.0)

    try:
        from genfacade.train import evaluate, fit
    except ModuleNotFoundError:
        return
    data = fit.load(Source.SYNTHETIC, cfg)
    for sp in (Split.TRAIN, Split.VAL):
        part = data.parts[sp]
        if len(part.ids):
            built_cases = evaluate.cases(part, list(range(len(part.ids))), Source.SYNTHETIC, cfg)
            assert len(built_cases) == len(part.ids)
