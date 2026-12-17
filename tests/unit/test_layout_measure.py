"""Парный замер локальной коррекции (gf#683): sidecar с временем, вызовами, токенами,
трассой попыток и сырыми ответами; выключенный режим ответ и файлы не меняет."""

import json
from pathlib import Path

from genfacade.metrics import realtest
from genfacade.models import stub
from genfacade.schema import Mode, Refusal
from genfacade.train.tokens import Answer, TokenError, bare, given_sides

MODE = Mode.WITH_OPENINGS
WORDS = ("<answer>", "<wall>")
GOOD_WORDS = (*WORDS, "ok")


class Fake:
    path = Path("fake-measure")

    def __init__(self, *answers):
        self.queue, self.calls = list(answers), 0

    def prompt(self, bare, mode, cfg):
        return mode

    def answers(self, prompt, bare, seed, cfg, n):
        self.calls += 1
        return [self._next() for _ in range(n)]

    def redo(self, prompt, bare, old, wall, seed, cfg):
        self.calls += 1
        return self._next()

    def _next(self):
        return self.queue.pop(0)


def _cfg(cfg, measure, **options):
    opts = {"attempts": 2, "measure_layout": measure, **options}
    layout = cfg.models.layout.model_copy(update=opts)
    return cfg.model_copy(update={"models": cfg.models.model_copy(update={"layout": layout})})


def _queue(sheet):
    return [TokenError("оборвался", list(WORDS)),
            Answer(list(GOOD_WORDS), sheet),
            TokenError("оборвался", list(WORDS)),
            TokenError("оборвался", list(WORDS))]


def _good(house):
    walls = bare(given_sides(house, MODE))
    return stub.layout_all(walls, stub.LayoutContext(house.spec, MODE, ""))


def test_measure_layout_default_is_off(cfg):
    assert getattr(cfg.models.layout, "measure_layout", None) is False


def test_answers_write_common_measure_only_when_enabled(house, cfg, tmp_path):
    given = {name: given_sides(house, MODE) for name in ("ok", "cut")}
    good = _good(house)
    off = tmp_path / "off"
    realtest.answers(given, MODE, _cfg(cfg, False), off, Fake(*_queue(good)))
    assert sorted(p.name for p in off.iterdir()) == ["cut.json", "ok.json"]
    assert not (off.parent / f"{off.name}.measure.json").exists()

    out = tmp_path / "on"
    realtest.answers(given, MODE, _cfg(cfg, True), out, Fake(*_queue(good)))
    side = out.parent / f"{out.name}.measure.json"
    assert side.exists()
    assert sorted(p.name for p in out.iterdir()) == ["cut.json", "ok.json"]
    for name in given:
        assert (out / f"{name}.json").read_text() == (off / f"{name}.json").read_text()

    measured = json.loads(side.read_text())
    assert set(measured) == set(given)
    ok, cut = measured["ok"], measured["cut"]
    assert ok["calls"] == cut["calls"] == 2
    assert ok["tokens"] == len(WORDS) + len(GOOD_WORDS)
    assert cut["tokens"] == 2 * len(WORDS)
    assert ok["raw"] == [None, good.model_dump(mode="json")]
    assert cut["raw"] == [None, None]
    for item in (ok, cut):
        assert isinstance(item["elapsed_s"], (int, float)) and item["elapsed_s"] >= 0
    errors = [a["error"] for a in ok["attempts"]]
    assert errors[1] is None and errors[0].startswith("ответ не разобран:")
    refused = json.loads((out / "cut.json").read_text())
    assert refused[realtest.REFUSED]["code"] == Refusal.MODEL_NO_ANSWER
    assert cut["attempts"] == refused["attempts"]
    assert all(a["error"].startswith("ответ не разобран:") for a in cut["attempts"])


def test_measure_redo_error(house, cfg, tmp_path):
    class Incomplete(Fake):
        def redo(self, *args):
            raise TokenError("стена оборвалась", list(GOOD_WORDS), wall=0)

    cfg = _cfg(cfg, True, wall_retry=True)
    model = Incomplete(TokenError("обрыв", list(WORDS), wall=0))
    realtest.answers({"cut": given_sides(house, MODE)}, MODE, cfg, tmp_path / "walls", model)
    stats = json.loads((tmp_path / "walls.measure.json").read_text())["cut"]
    assert stats["batches"] == stats["wall_retries"] == 1
    assert stats["calls"] == 2
    assert stats["raw"] == [None, None]
    assert stats["tokens"] == len(WORDS) + len(GOOD_WORDS)
