"""Модель шага 4 (gf#107): сэмплирование с KV-кэшем даёт тот же ответ, что без кэша;
чекпойнт грузится, условие кончается `<answer>`, чужой словарь — отказ.
"""

import pytest
import tiny_model
import torch

from genfacade import config
from genfacade.config import GPTSize, Sampling
from genfacade.models import layout
from genfacade.models.stub import ModelError
from genfacade.render.svg import sheet_svg
from genfacade.schema import Device, Mode
from genfacade.train import sampling, tokens
from genfacade.train.tokens import Mark, TokenError

# долгий: torch — вне быстрой проверки перед коммитом (gf#165)
pytestmark = pytest.mark.slow

VOCAB, LENGTH = 11, 12
TINY = GPTSize(block=16, layers=2, heads=2, width=8, dropout=0.0)


@pytest.fixture
def model():
    torch.manual_seed(0)
    return sampling.build_model(TINY, VOCAB).eval()


def test_cached_step_gives_the_same_logits_as_full_pass(model):
    idx = torch.randint(0, VOCAB, (3, LENGTH))
    prompt = 4
    with torch.no_grad():
        logits, past = model.step(idx[:, :prompt])
        cached = [logits]
        for i in range(prompt, LENGTH):
            logits, past = model.step(idx[:, i:i + 1], past)
            cached.append(logits)
        full = [model(idx[:, :i])[0] for i in range(prompt, LENGTH + 1)]
    for a, b in zip(cached, full, strict=True):
        torch.testing.assert_close(a, b, rtol=1e-4, atol=1e-5)


def test_answer_stops_at_end_or_window(model):
    sampler = sampling.Sampler(model, end=0, bf16=False)
    opts = Sampling(temperature=1.0, top_k=0)
    torch.manual_seed(1)
    for ids in sampler.answer(torch.randint(1, VOCAB, (4, 5)), opts):
        assert ids[-1] == 0 or 5 - 1 + len(ids) == TINY.block
        assert 0 not in ids[:-1]


def test_answer_stops_at_any_given_token(model):
    """Стоп — любой из заданных токенов (`<wall>` — досэмплировать одну стену, gf#213): после
    него страж токенов не видит; токен условия, на котором ответ начинается, — не стоп."""
    sampler = sampling.Sampler(model, end=0, bf16=False)
    torch.manual_seed(1)
    stops, guards = frozenset({1, 2}), [_Ban([])]
    prompt = torch.tensor([[3, 4, 5, 6, 1]])
    ids = sampler.answer(prompt, Sampling(temperature=1.0, top_k=0), guards, stops)[0]
    assert ids[-1] in stops and not stops & set(ids[1:-1])
    assert guards[0].seen == ids[1:]                 # дальше стопа не сэмплировал


@pytest.fixture
def checkpoint(tmp_path, cfg):
    torch.manual_seed(0)  # веса необученной модели — одни и те же: иначе ответ порой не разбирается
    return tiny_model.save(tmp_path / "model.pt", cfg)


def _settings(cfg, path):
    return cfg.models.layout.model_copy(update={"checkpoint": path, "device": Device.CPU})


def test_layout_prompt_ends_with_answer_mark(checkpoint, cfg, lay_out):
    """`<answer>` в корпусе — первый токен ответа: без него модель продолжает условие."""
    model = layout.load(_settings(cfg, checkpoint))
    bare = tokens.bare(lay_out())
    prompt = model.prompt(bare, Mode.WITH_OPENINGS, cfg).ids
    assert [model.words[i] for i in prompt] == [
        *tokens.condition(bare, Mode.WITH_OPENINGS, cfg), Mark.ANSWER]


@pytest.mark.parametrize("constrain", [False, True])
def test_guard_makes_untrained_answer_readable(checkpoint, cfg, lay_out, constrain):
    """Необученная модель без стража отвечает мусором; страж (gf#177, gf#197) держит грамматику
    ответа — тот же ответ разбирается в лист (gf#208)."""
    settings = _settings(cfg, checkpoint).model_copy(update={"constrain": constrain})
    run = cfg.model_copy(update={"models": cfg.models.model_copy(update={"layout": settings})})
    model = layout.load(settings)
    bare = tokens.bare(lay_out())
    prompt = model.prompt(bare, Mode.WITH_OPENINGS, run)
    if not constrain:
        with pytest.raises(TokenError):
            model.answer(prompt, bare, 0, run)
    else:
        sheet = model.answer(prompt, bare, 0, run).sheet
        assert len(sheet.facades) == len(bare.facades)


@pytest.fixture
def asked(checkpoint, cfg, lay_out):
    """Крошечная модель, простой дом после развёртки и условие на него."""
    model = layout.load(_settings(cfg, checkpoint))
    bare = tokens.bare(lay_out())
    return model, bare, model.prompt(bare, Mode.WITH_OPENINGS, cfg)


def test_answers_in_one_batch_each_with_own_guard(asked, cfg):
    """Пачка ответов для «лучшего из N» (gf#213): у каждого свой страж — каждый разбирается;
    ответы разные; пачка из одного — тот же ответ, что `answer`."""
    model, bare, prompt = asked
    many = model.answers(prompt, bare, 0, cfg, 3)
    assert all(len(a.sheet.facades) == len(bare.facades) for a in many)
    assert len({tuple(a.words) for a in many}) == 3
    assert model.answers(prompt, bare, 5, cfg, 1)[0] == model.answer(prompt, bare, 5, cfg)


def _redo_changes_only(asked, cfg, old, source, wall: int) -> None:
    """Досэмплирование стены wall по source (ответ или неразобранный ответ) меняет в доме
    old только её."""
    model, bare, prompt = asked
    new = model.redo(prompt, bare, source, wall, 1, cfg)
    same = [a == b for a, b in zip(old.sheet.facades, new.sheet.facades, strict=True)]
    assert same == [i != wall for i in range(len(same))]


def test_redo_changes_only_its_wall(asked, cfg):
    """Перегенерация одной стены (gf#213): слова до её `<wall>` и после неё — прежние, остальные
    стены дома не меняются, а она — сэмплирована заново."""
    model, bare, prompt = asked
    old = model.answer(prompt, bare, 0, cfg)
    for wall in range(len(bare.facades)):
        _redo_changes_only(asked, cfg, old, old, wall)


@pytest.mark.parametrize("wall", [0, -1])
def test_undecodable_wall_is_named_and_redone_alone(asked, cfg, wall):
    """gf#294: лишний `<types>` в стене — ответ не разбирается, TokenError называет эту стену
    (в последней — тоже), а досэмплирование по нему меняет только её."""
    model, bare, prompt = asked
    old = model.answer(prompt, bare, 0, cfg)
    wall %= len(bare.facades)
    at = [i for i, w in enumerate(old.words) if w == Mark.WALL][wall] + 1
    words = [*old.words[:at], Mark.TYPES, *old.words[at:]]
    broken = model._tried([model.number[w] for w in words], bare, cfg)
    assert isinstance(broken, TokenError) and broken.wall == wall and broken.words == words
    _redo_changes_only(asked, cfg, old, broken, wall)


def test_cut_before_first_wall_has_no_wall(asked, cfg):
    """Обрыв до первой `<wall>` — стену не определить: wall None, брак всего ответа."""
    model, bare, _ = asked
    cut = model._tried([model.number[Mark.ANSWER], model.number[Mark.TYPES]], bare, cfg)
    assert isinstance(cut, TokenError) and cut.wall is None


def test_layout_refuses_model_with_other_vocabulary(checkpoint, cfg, lay_out):
    data = torch.load(checkpoint, weights_only=True)
    torch.save(data | {"vocabulary": [*data["vocabulary"][:-1], "lost"]}, checkpoint)
    model = layout.load(_settings(cfg, checkpoint))
    with pytest.raises(ModelError, match="словарь модели"):
        model.prompt(tokens.bare(lay_out()), Mode.WITH_OPENINGS, cfg)


def test_layout_refuses_prompt_longer_than_window(checkpoint, cfg, lay_out):
    """Условие дома не помещается в окно модели — отказ с причиной, а не падение прохода
    модели посреди прогона и не обрезанный ответ (новая запись токенов длиннее, gf#212)."""
    data = torch.load(checkpoint, weights_only=True)
    short = TINY.model_copy(update={"block": 8})
    model = sampling.build_model(short, len(data["vocabulary"]))
    torch.save(data | {"model": model.state_dict(), "size": short.model_dump()}, checkpoint)
    with pytest.raises(ModelError, match="окно модели — 8"):
        layout.load(_settings(cfg, checkpoint)).prompt(tokens.bare(lay_out()),
                                                       Mode.WITH_OPENINGS, cfg)


class _Ban:
    """Страж, запрещающий одни и те же токены на каждом шаге."""

    def __init__(self, ids):
        self.ids, self.seen = list(ids), []

    def step(self, token):
        self.seen.append(token)

    def banned(self):
        return self.ids


def test_guarded_tokens_are_never_picked(model):
    sampler = sampling.Sampler(model, end=0, bf16=False)
    guards = [_Ban(range(1, 6)), None]
    torch.manual_seed(2)
    prompts = [sampling.Prompt([7, 8, 9], g) for g in guards]
    guarded, free = sampling.answer_all(sampler, prompts, Sampling(temperature=1.0, top_k=0), 2)
    assert not set(guarded[1:]) & set(range(1, 6))
    assert guards[0].seen == guarded[1:]        # страж видел все выбранные токены, по порядку
    assert set(free[1:]) & set(range(1, 6))     # без стража те же токены выпадают


class _BanAllAt(_Ban):
    """Страж, который до шага `at` не пускает стоп (0), а на шаге `at` запрещает всё."""

    def __init__(self, at, vocab):
        super().__init__([0])
        self.at, self.vocab = at, vocab

    def banned(self):
        return list(range(self.vocab)) if len(self.seen) == self.at else [0]


def test_row_with_everything_banned_is_blocked_not_sampled(model):
    """Страж запретил все токены (gf#257): строка не сэмплируется — на CUDA softmax из одних −∞
    дал бы произвольный токен, на процессоре multinomial падал. Её ответ кончается BLOCKED на
    шаге запрета, соседние строки пачки живут своей жизнью."""
    sampler = sampling.Sampler(model, end=0, bf16=False)
    torch.manual_seed(3)
    for top_k in (0, 3):
        guards = [_BanAllAt(2, VOCAB), _Ban([0]), None]       # страж помнит прочитанное
        prompts = [sampling.Prompt([7, 8, 9], g) for g in guards]
        blocked, alive, free = sampling.answer_all(
            sampler, prompts, Sampling(temperature=1.0, top_k=top_k), 3)
        assert len(blocked) == 1 + 2 + 1 and blocked[-1] == sampling.BLOCKED
        assert sampling.BLOCKED not in blocked[:-1]
        assert sampling.BLOCKED not in alive + free
        assert len(alive) > 4                     # сосед не оборван запретом соседа


def test_layout_reports_blocked_row_and_keeps_the_others(asked, cfg, monkeypatch):
    """Пачка ответов (`Layout.answers`): запертая стражем строка — TokenError с понятной
    причиной, остальные строки пачки разобраны."""
    model, bare, prompt = asked
    real = model._guard
    made = []
    monkeypatch.setattr(model, "_guard", lambda *a: made.append(0) or (
        _BanAllAt(3, len(model.words)) if len(made) == 1 else real(*a)))
    first, second = model.answers(prompt, bare, 0, cfg, 2)
    assert isinstance(first, TokenError) and str(first) == layout.BLOCKED_REASON
    assert len(second.sheet.facades) == len(bare.facades)


def test_cut_answer_keeps_its_words(asked, cfg, monkeypatch):
    """Датчик обрыва (gf#257): страж не пускает `<end>` — ответ доходит до края окна модели и не
    разбирается; TokenError несёт его слова от `<answer>` — по ним видно, чем занято окно."""
    model, bare, prompt = asked
    monkeypatch.setattr(model, "_guard", lambda *a: _Ban([model.vocab.end]))
    cut = model.answers(prompt, bare, 0, cfg, 1)[0]
    assert isinstance(cut, TokenError)
    assert cut.words[0] == Mark.ANSWER and Mark.END not in cut.words
    assert len(prompt.ids) - 1 + len(cut.words) == model.sampler.model.config.block_size


def test_model_accepts_house_with_kind_it_was_not_trained_on(checkpoint, cfg, lay_out, tmp_path):
    """gf#318: вид выводимого элемента — не токен условия, поэтому модель, сохранённая со словарём
    до появления вида, принимает дом с этим видом: условие то же, ответ разбирается, лист
    рисуется. Новый вид — запись config/derive.toml, словарь тот же."""
    folder = tmp_path / "grown"
    folder.mkdir()
    (folder / "derive.toml").write_text(
        '[shutters.never_seen]\nshape = "batten_z"\nshare = 0.5\n'
        '[canopy.never_seen]\nshape = "arched"\npad_m = 0.3\ngap_m = 0.05\nheight_m = 0.3\n')
    grown = config.load(folder)
    settings = _settings(cfg, checkpoint)
    model = layout.load(settings)
    sheet = lay_out()

    def house(shutters: str, canopy: str):
        trim = sheet.spec.trim.model_copy(update={"shutters": shutters, "canopy": canopy})
        return tokens.bare(sheet.model_copy(update={
            "spec": sheet.spec.model_copy(update={"trim": trim})}))

    seen, unseen = house("panel", "flat"), house("never_seen", "never_seen")
    assert not any("never_seen" in w for w in model.words)    # вида нет в словаре чекпойнта
    prompt = model.prompt(unseen, Mode.WITH_OPENINGS, grown)  # условие записывается и принимается
    assert prompt.ids == model.prompt(seen, Mode.WITH_OPENINGS, cfg).ids
    bare = unseen
    run = grown.model_copy(update={"models": grown.models.model_copy(update={
        "layout": settings.model_copy(update={"constrain": True})})})
    answer = model.answer(prompt, bare, 0, run).sheet
    assert len(answer.facades) == len(bare.facades)
    assert sheet_svg(answer, grown)


def test_kv_cache_and_left_padding_match_single_prompts(model):
    """gf#508: предвыделенный `KVCache` и левый паддинг в `answer_all` дают те же логиты и
    ответы на условиях разной длины, что прогон каждого условия по одному без паддинга."""
    sampler = sampling.Sampler(model, end=0, bf16=False)
    greedy = Sampling(temperature=1.0, top_k=1)
    assert sampling.answer_all(sampler, [], greedy, batch=4) == []
    raw = [[3, 4, 5, 1], [2, 3, 4, 5, 6, 7, 8, 9, 1], [6, 7, 8, 9, 10, 1]]
    singles = [sampling.answer_all(sampler, [sampling.Prompt(ids, _Ban([]))], greedy, batch=1)[0]
               for ids in raw]
    guards = [_Ban([]) for _ in raw]
    batched = sampling.answer_all(
        sampler, [sampling.Prompt(ids, g) for ids, g in zip(raw, guards, strict=True)],
        greedy, batch=len(raw))
    assert batched == singles
    assert all(g.seen for g in guards)
    # Проверка эквивалентности `step_cached` со старым `step`
    idx = torch.tensor([[3, 4, 5, 1]])
    logits_old, past = model.step(idx)
    logits_old2, _ = model.step(torch.tensor([[7]]), past)
    cache = model.new_cache(1, model.config.block_size, idx.device, logits_old.dtype)
    logits_new = model.step_cached(idx, cache)
    logits_new2 = model.step_cached(torch.tensor([[7]]), cache)
    assert torch.allclose(logits_old, logits_new, atol=1e-5)
    assert torch.allclose(logits_old2, logits_new2, atol=1e-5)


def test_legacy_checkpoint_prompt_and_warm_start(tmp_path, cfg, lay_out):
    from genfacade.train import fit

    old = cfg.model_copy(update={"tokens": cfg.tokens.model_copy(update={"max_m": 20.0})})
    path = tiny_model.save(tmp_path / "legacy.pt", old)
    init = torch.load(path, weights_only=True)
    words = tokens.vocabulary(cfg)
    assert words[:-200] == init["vocabulary"]
    model = layout.load(_settings(cfg, path))
    bare = tokens.bare(lay_out())
    prompt = model.prompt(bare, Mode.BLIND, cfg)
    assert len(prompt.ids) == len(tokens.condition(bare, Mode.BLIND, cfg)) - 4 + 1
    target = sampling.build_model(tiny_model.SIZE, len(words))
    fit._start_from(target, init, words)
    torch.testing.assert_close(target.lm_head.weight[:-200], init["model"]["lm_head.weight"])
