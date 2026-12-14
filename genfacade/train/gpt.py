"""GPT для модели шага 4 — `model.py` из nanoGPT (gf#106, выбор — низ docs/tasks/gf-0106.md).

Источник: https://github.com/karpathy/nanoGPT/blob/f08abb45bd2285627d17da16daea14dda7e7253e/model.py
Copyright (c) 2022 Andrej Karpathy, лицензия MIT — текст ниже.

Что изменено: импорты под своими именами и проверки исключениями (правила кода репо); fused
AdamW — аргументом, а не по имени устройства; убраны загрузка весов GPT-2 (`from_pretrained`),
обрезка окна, оценка MFU, медленное внимание без `scaled_dot_product_attention` (torch ≥ 2 у нас
всегда) и `generate` — сэмплирование с остановкой на `<end>` в genfacade/train/sampling.py;
добавлен KV-кэш для сэмплирования (`step`, аргумент `past` у внимания и блока). Сама
модель — слои, инициализация, loss с `ignore_index=-1`, группы AdamW — как в оригинале.

    Permission is hereby granted, free of charge, to any person obtaining a copy of this
    software and associated documentation files (the "Software"), to deal in the Software
    without restriction, including without limitation the rights to use, copy, modify, merge,
    publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons
    to whom the Software is furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in all copies or
    substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
    INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR
    PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE
    FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
    OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
    DEALINGS IN THE SOFTWARE.
"""

import math
from dataclasses import dataclass

import torch
from torch import nn
from torch.nn import functional

IGNORE = -1  # метка позиции, которая не идёт в loss: условие и паддинг


@dataclass
class GPTConfig:
    block_size: int
    vocab_size: int
    n_layer: int
    n_head: int
    n_embd: int
    dropout: float = 0.0
    bias: bool = True


class LayerNorm(nn.Module):
    """LayerNorm с необязательным bias: в PyTorch нельзя просто bias=False."""

    def __init__(self, ndim, bias):
        super().__init__()
        self.weight = nn.Parameter(torch.ones(ndim))
        self.bias = nn.Parameter(torch.zeros(ndim)) if bias else None

    def forward(self, x):
        return functional.layer_norm(x, self.weight.shape, self.weight, self.bias, 1e-5)


class KVCache:
    """Предвыделенный KV-кэш слоёв трансформера без `torch.cat` на каждом шаге (gf#508).
    При левом паддинге `pad_lens` хранит число фиктивных позиций слева в каждой строке пачки."""

    def __init__(self, k: list[torch.Tensor], v: list[torch.Tensor],
                 pad_lens: torch.Tensor | None = None):
        self.k, self.v = k, v
        self.pos = 0
        self.pad_lens = pad_lens


class CausalSelfAttention(nn.Module):

    def __init__(self, config):
        super().__init__()
        if config.n_embd % config.n_head:
            raise ValueError(f"n_embd {config.n_embd} не делится на n_head {config.n_head}")
        self.c_attn = nn.Linear(config.n_embd, 3 * config.n_embd, bias=config.bias)
        self.c_proj = nn.Linear(config.n_embd, config.n_embd, bias=config.bias)
        self.resid_dropout = nn.Dropout(config.dropout)
        self.n_head = config.n_head
        self.n_embd = config.n_embd
        self.dropout = config.dropout

    def forward(self, x, past=None, cache: KVCache | None = None, layer: int = 0,
                attn_mask: torch.Tensor | None = None):
        """past — кортеж `(k, v)` прошлой длины; cache — предвыделенный `KVCache` (gf#508)."""
        b, t, c = x.size()
        q, k, v = self.c_attn(x).split(self.n_embd, dim=2)
        k = k.view(b, t, self.n_head, c // self.n_head).transpose(1, 2)
        q = q.view(b, t, self.n_head, c // self.n_head).transpose(1, 2)
        v = v.view(b, t, self.n_head, c // self.n_head).transpose(1, 2)
        if cache is not None:
            p = cache.pos
            cache.k[layer][:, :, p:p + t, :] = k
            cache.v[layer][:, :, p:p + t, :] = v
            k_all = cache.k[layer][:, :, :p + t, :]
            v_all = cache.v[layer][:, :, :p + t, :]
            y = functional.scaled_dot_product_attention(
                q, k_all, v_all, attn_mask=attn_mask, dropout_p=0,
                is_causal=(attn_mask is None and p == 0))
            y = y.transpose(1, 2).contiguous().view(b, t, c)
            return self.resid_dropout(self.c_proj(y)), None
        if past is not None:
            if t != 1:
                raise ValueError(f"с кэшем — по одному токену, а пришло {t}")
            k, v = torch.cat((past[0], k), dim=2), torch.cat((past[1], v), dim=2)
        # причинная маска: токен видит только предыдущие — поэтому правый паддинг не мешает;
        # с кэшем новый токен один и видит все прошлые — маска не нужна
        y = functional.scaled_dot_product_attention(
            q, k, v, attn_mask=None, dropout_p=self.dropout if self.training else 0,
            is_causal=past is None)
        y = y.transpose(1, 2).contiguous().view(b, t, c)
        return self.resid_dropout(self.c_proj(y)), (k, v)


class MLP(nn.Module):

    def __init__(self, config):
        super().__init__()
        self.c_fc = nn.Linear(config.n_embd, 4 * config.n_embd, bias=config.bias)
        self.gelu = nn.GELU()
        self.c_proj = nn.Linear(4 * config.n_embd, config.n_embd, bias=config.bias)
        self.dropout = nn.Dropout(config.dropout)

    def forward(self, x):
        return self.dropout(self.c_proj(self.gelu(self.c_fc(x))))


class Block(nn.Module):

    def __init__(self, config):
        super().__init__()
        self.ln_1 = LayerNorm(config.n_embd, bias=config.bias)
        self.attn = CausalSelfAttention(config)
        self.ln_2 = LayerNorm(config.n_embd, bias=config.bias)
        self.mlp = MLP(config)

    def forward(self, x, past=None, cache: KVCache | None = None, layer: int = 0,
                attn_mask: torch.Tensor | None = None):
        y, present = self.attn(self.ln_1(x), past, cache=cache, layer=layer, attn_mask=attn_mask)
        x = x + y
        return x + self.mlp(self.ln_2(x)), present


class Transformer(nn.ModuleDict):
    """Имена слоёв в чекпойнте и их конкретные типы."""

    wte: nn.Embedding
    wpe: nn.Embedding
    drop: nn.Dropout
    h: nn.ModuleList
    ln_f: LayerNorm


class GPT(nn.Module):

    def __init__(self, config):
        super().__init__()
        self.config = config
        self.transformer = Transformer({
            "wte": nn.Embedding(config.vocab_size, config.n_embd),
            "wpe": nn.Embedding(config.block_size, config.n_embd),
            "drop": nn.Dropout(config.dropout),
            "h": nn.ModuleList([Block(config) for _ in range(config.n_layer)]),
            "ln_f": LayerNorm(config.n_embd, bias=config.bias),
        })
        self.lm_head = nn.Linear(config.n_embd, config.vocab_size, bias=False)
        self.transformer.wte.weight = self.lm_head.weight  # weight tying
        self.apply(self._init_weights)
        # масштабированная инициализация проекций в остаток — как в статье GPT-2
        for pn, p in self.named_parameters():
            if pn.endswith("c_proj.weight"):
                nn.init.normal_(p, mean=0.0, std=0.02 / math.sqrt(2 * config.n_layer))

    def get_num_params(self, non_embedding=True):
        """Число параметров; позиционные эмбеддинги — без них по умолчанию, токенные делят
        веса с выходным слоем и считаются."""
        n_params = sum(p.numel() for p in self.parameters())
        if non_embedding:
            n_params -= self.transformer.wpe.weight.numel()
        return n_params

    def _init_weights(self, module):
        if isinstance(module, nn.Linear):
            nn.init.normal_(module.weight, mean=0.0, std=0.02)
            if module.bias is not None:
                nn.init.zeros_(module.bias)
        elif isinstance(module, nn.Embedding):
            nn.init.normal_(module.weight, mean=0.0, std=0.02)

    def forward(self, idx, targets=None):
        x, _ = self._hidden(idx, None)
        if targets is None:  # при генерации выходной слой нужен только на последней позиции
            return self.lm_head(x[:, [-1], :]), None
        logits = self.lm_head(x)
        loss = functional.cross_entropy(logits.view(-1, logits.size(-1)), targets.view(-1),
                                        ignore_index=IGNORE)
        return logits, loss

    def new_cache(self, batch_size: int, max_len: int, device: torch.device,
                  dtype: torch.dtype, pad_lens: torch.Tensor | None = None) -> KVCache:
        """Предвыделенный KV-кэш на `max_len` позиций (gf#508)."""
        shape = (batch_size, self.config.n_head, max_len, self.config.n_embd // self.config.n_head)
        k = [torch.empty(shape, device=device, dtype=dtype) for _ in range(self.config.n_layer)]
        v = [torch.empty(shape, device=device, dtype=dtype) for _ in range(self.config.n_layer)]
        return KVCache(k, v, pad_lens)

    def step_cached(self, idx: torch.Tensor, cache: KVCache) -> torch.Tensor:
        """Сэмплирование с предвыделенным `KVCache` и опциональным левым паддингом (gf#508)."""
        x, _ = self._hidden(idx, None, cache)
        return self.lm_head(x[:, [-1], :])

    def step(self, idx, past=None):
        """Сэмплирование с KV-кэшем: без past — всё условие, с past — один новый токен.
        Вернуть логиты последней позиции и кэш всех слоёв."""
        x, present = self._hidden(idx, past)
        return self.lm_head(x[:, [-1], :]), present

    def _hidden(self, idx, past, cache: KVCache | None = None):
        _, t = idx.size()
        if cache is not None:
            start = cache.pos
            if start + t > cache.k[0].size(2):
                raise ValueError(f"последовательность {start + t} длиннее буфера "
                                 f"{cache.k[0].size(2)}")
            raw_pos = torch.arange(start, start + t, dtype=torch.long, device=idx.device)
            if cache.pad_lens is None:
                pos, mask = raw_pos, None
            else:
                pos = (raw_pos.unsqueeze(0) - cache.pad_lens.unsqueeze(1)).clamp(
                    0, self.config.block_size - 1)
                mask = _pad_mask(cache.pad_lens, start, t)
        else:
            start = 0 if past is None else past[0][0].size(2)
            if start + t > self.config.block_size:
                raise ValueError(f"последовательность {start + t} длиннее окна "
                                 f"{self.config.block_size}")
            pos, mask = torch.arange(start, start + t, dtype=torch.long, device=idx.device), None
        x = self.transformer.drop(self.transformer.wte(idx) + self.transformer.wpe(pos))
        present = []
        for i, block in enumerate(self.transformer.h):
            x, kv = block(x, None if past is None else past[i], cache=cache, layer=i,
                          attn_mask=mask)
            if cache is None:
                present.append(kv)
        if cache is not None:
            cache.pos += t
        return self.transformer.ln_f(x), present

    def configure_optimizers(self, weight_decay, learning_rate, betas, fused):
        """AdamW: матрицы и эмбеддинги — с weight decay, bias и LayerNorm — без."""
        params = [p for p in self.parameters() if p.requires_grad]
        groups = [
            {"params": [p for p in params if p.dim() >= 2], "weight_decay": weight_decay},
            {"params": [p for p in params if p.dim() < 2], "weight_decay": 0.0},
        ]
        return torch.optim.AdamW(groups, lr=learning_rate, betas=betas,
                                 fused=fused)


def _pad_mask(pad_lens: torch.Tensor, start: int, t: int) -> torch.Tensor:
    """Булева маска внимания `(b, 1, t, start + t)` при левом паддинге: запрещает смотреть
    на фиктивные позиции `< pad_lens`, а при prefill (`start == 0`) добавляет причинность.
    Для самих фиктивных позиций `q < pad_lens` разрешает диагональ, чтобы softmax не дал NaN."""
    k_idx = torch.arange(start + t, device=pad_lens.device).unsqueeze(0)
    valid_k = k_idx >= pad_lens.unsqueeze(1)
    if start > 0:
        return valid_k[:, None, None, :]
    q_idx = torch.arange(t, device=pad_lens.device)
    causal = k_idx <= q_idx.unsqueeze(1)
    diag = k_idx == q_idx.unsqueeze(1)
    return ((valid_k.unsqueeze(1) & causal.unsqueeze(0)) | diag.unsqueeze(0)).unsqueeze(1)
