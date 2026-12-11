"""Ответ модели шага 4 на условие — токен за токеном до `<end>`.

Общий для проверки после обучения (train/fit.py, gf#106) и конвейера (models/layout.py, gf#107).
Сэмплирование — как `generate` в nanoGPT (температура, top-k), но с KV-кэшем и остановкой на
`<end>`.
"""

from typing import NamedTuple, Protocol

import torch

from genfacade.config import GPTSize, Sampling
from genfacade.schema import Device
from genfacade.train.gpt import GPT, GPTConfig


def device(choice: Device) -> torch.device:
    if choice is Device.AUTO:
        return torch.device(Device.CUDA if torch.cuda.is_available() else Device.CPU)
    return torch.device(choice)


def build_model(size: GPTSize, vocabulary: int) -> GPT:
    return GPT(GPTConfig(block_size=size.block, vocab_size=vocabulary, n_layer=size.layers,
                         n_head=size.heads, n_embd=size.width, dropout=size.dropout))


# Вместо стопового токена в ответе строки, у которой страж запретил все токены: ответ не годен,
# а не оборван (gf#257). Не номер словаря — разбор ответа (`Layout`) узнаёт его и отказывает.
BLOCKED = -1


class Guard(Protocol):
    """Страж одного ответа: читает выбранные токены и называет запрещённые следующим."""

    def step(self, token: int) -> None: ...

    def banned(self) -> list[int]: ...


class Prompt(NamedTuple):
    """Условие до `<answer>` включительно и, если надо, страж ответа на него."""

    ids: list[int]
    guard: Guard | None = None


class Sampler:
    """Модель на своём устройстве: прямой проход (на GPU — в bfloat16) и дописывание ответа."""

    def __init__(self, model: GPT, end: int, bf16: bool):
        self.model, self.end = model, end
        self.device = next(model.parameters()).device
        self.bf16 = bf16 and self.device.type == Device.CUDA

    def autocast(self):
        return torch.autocast(self.device.type, dtype=torch.bfloat16, enabled=self.bf16)

    @torch.no_grad()
    def answer(self, prompts: torch.Tensor, opts: Sampling,
               guards: list[Guard | None] | None = None,
               stops: frozenset[int] | None = None,
               pad_lens: list[int] | None = None) -> list[list[int]]:
        """Дописывать токены, пока у всех не будет стопового (по умолчанию `<end>`) или не
        кончится окно; вернуть ответы от последнего токена условия (`<answer>`) до стопового
        включительно; у строки, где страж запретил все токены, ответ кончается `BLOCKED` вместо
        стопового (остальные строки пачки живут дальше). Стоп `<wall>` — досэмплировать одну
        стену (gf#213). При разной длине условий в пачке `pad_lens` задаёт левый паддинг —
        каждая строка сохраняет свои абсолютные позиции (gf#508). Предвыделенный `KVCache`
        убирает `torch.cat` на каждом шаге."""
        self.model.eval()
        stops = stops or frozenset({self.end})
        stop = torch.tensor(sorted(stops), device=self.device)
        idx = prompts.to(self.device)
        b, t0 = idx.size()
        has_pad = pad_lens is not None and any(pad_lens)
        pad_t = torch.tensor(pad_lens, dtype=torch.long, device=self.device) if has_pad else None
        max_pad = max(pad_lens) if has_pad and pad_lens else 0
        block = self.model.config.block_size
        max_buf = block + max_pad
        dtype = torch.bfloat16 if self.bf16 else next(self.model.parameters()).dtype
        cache = self.model.new_cache(b, max_buf, self.device, dtype, pad_t)
        out = torch.empty((b, max_buf), dtype=torch.long, device=self.device)
        out[:, :t0] = idx
        done = torch.zeros(b, dtype=torch.bool, device=self.device)
        blocked = torch.zeros_like(done)
        limit = (pad_t + block) if pad_t is not None else None
        cur, start = t0, t0 - 1
        with self.autocast():
            logits = self.model.step_cached(idx, cache)
        while True:
            nxt, dead = _pick(_forbid(logits[:, -1, :].float(), guards), opts, int(stop[0]))
            blocked |= dead & ~done     # после стопа страж может запретить всё — это не брак
            _observe(guards, nxt)
            out[:, cur] = nxt.squeeze(1)
            cur += 1
            done |= torch.isin(nxt.squeeze(1), stop)
            if limit is not None:
                done |= cur >= limit
            if done.all() or cur >= max_buf:
                break
            with self.autocast():
                logits = self.model.step_cached(nxt, cache)
        return _answers(out[:, :cur], start, stops, blocked, pad_lens if has_pad else None, block)


def answer_all(sampler: Sampler, prompts: list[Prompt], opts: Sampling,
               batch: int) -> list[list[int]]:
    """Ответы на много условий: пачками до `batch` условий с сортировкой по длине и левым
    паддингом при разных длинах (gf#508), в том же порядке, что `prompts`."""
    if not prompts:
        return []
    order = sorted(range(len(prompts)), key=lambda i: len(prompts[i].ids))
    answers: list[list[int]] = [[] for _ in prompts]
    for start in range(0, len(order), batch):
        group = order[start:start + batch]
        max_len = max(len(prompts[i].ids) for i in group)
        pad_lens = [max_len - len(prompts[i].ids) for i in group]
        rows = [[0] * pad + prompts[i].ids for i, pad in zip(group, pad_lens, strict=True)]
        stacked = torch.tensor(rows, dtype=torch.long)
        guards = [prompts[i].guard for i in group]
        got = sampler.answer(stacked, opts, guards, pad_lens=pad_lens if any(pad_lens) else None)
        for i, ids in zip(group, got, strict=True):
            answers[i] = ids
    return answers


def _forbid(logits: torch.Tensor, guards: list[Guard | None] | None) -> torch.Tensor:
    """Запрещённые стражами токены — логиты −∞: их вероятность ноль."""
    for row, g in enumerate(guards or []):
        if g is not None and (banned := g.banned()):
            logits[row, banned] = -float("inf")
    return logits


def _observe(guards: list[Guard | None] | None, nxt: torch.Tensor) -> None:
    if not guards or not any(guards):
        return
    chosen = nxt.squeeze(1).tolist()
    for g, token in zip(guards, chosen, strict=True):
        if g is not None:
            g.step(token)


def _pick(logits: torch.Tensor, opts: Sampling, stop: int) -> tuple[torch.Tensor, torch.Tensor]:
    """Следующий токен: температура, top-k, случайный выбор по вероятностям — как в nanoGPT.
    Строка, где все логиты −∞ (страж запретил всё), не сэмплируется: softmax дал бы NaN, на
    процессоре multinomial падает, на CUDA молча отдаёт произвольный токен. Ей достаётся `stop`,
    она помечена в маске второго значения."""
    logits = logits / opts.temperature
    if opts.top_k:
        v, _ = torch.topk(logits, min(opts.top_k, logits.size(-1)))
        logits[logits < v[:, [-1]]] = -float("inf")
    dead = torch.isneginf(logits).all(dim=-1)
    logits[dead] = 0.0
    nxt = torch.multinomial(torch.softmax(logits, dim=-1), num_samples=1)
    nxt[dead] = stop
    return nxt, dead


def _answers(idx: torch.Tensor, start: int, stops: frozenset[int],
             blocked: torch.Tensor, pad_lens: list[int] | None = None,
             block: int | None = None) -> list[list[int]]:
    """Ответы по строкам idx от токена start; у запертой стражем стоповый токен заменён BLOCKED.
    При левом паддинге строка обрезается не дальше своего окна `pad + block`."""
    rows = idx[:, start:].tolist()
    if pad_lens is not None and block is not None:
        rows = [row[:max(1, pad + block - start)] for row, pad in zip(rows, pad_lens, strict=True)]
    cut = [_cut(row, stops) for row in rows]
    return [[*ids[:-1], BLOCKED] if dead else ids
            for ids, dead in zip(cut, blocked.tolist(), strict=True)]


def _cut(ids: list[int], stops: frozenset[int]) -> list[int]:
    """До первого стопового после токена условия: сам он (`<wall>` стены, которую
    досэмплируют) — не стоп."""
    at = next((i for i, t in enumerate(ids) if i and t in stops), None)
    return ids if at is None else ids[:at + 1]
