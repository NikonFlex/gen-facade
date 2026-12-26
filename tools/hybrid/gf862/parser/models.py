"""Компактные CPU-модели Блока 4 (gf#862): PureNeuralParser и HybridBinder."""

import os

import torch
from torch import nn

from .parser_data import NGRAM_BUCKETS, NODE_FEAT_DIM, VOCAB_SIZE
from .schema import STRUCT_FLAGS

TRAIN_SEED_PURE = 862401
TRAIN_SEED_HYBRID = 862402


def set_single_thread() -> None:
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["MKL_NUM_THREADS"] = "1"
    torch.set_num_threads(1)


class PureNeuralParser(nn.Module):
    """Чистая нейросеть без правил: char n-gram + BiGRU -> флаги, связи, число."""

    def __init__(
        self,
        buckets: int = NGRAM_BUCKETS,
        vocab_size: int = VOCAB_SIZE,
        node_dim: int = NODE_FEAT_DIM,
    ) -> None:
        super().__init__()
        self.ngram_proj = nn.Sequential(nn.Linear(buckets, 64), nn.GELU(), nn.Dropout(0.15))
        self.char_embed = nn.Embedding(vocab_size, 24, padding_idx=0)
        self.gru = nn.GRU(24, 32, batch_first=True, bidirectional=True)
        self.fusion = nn.Sequential(
            nn.Linear(128, 96),
            nn.LayerNorm(96),
            nn.GELU(),
            nn.Dropout(0.15),
        )
        self.flag_head = nn.Linear(96, len(STRUCT_FLAGS))
        self.num_head = nn.Linear(96, 1)
        self.node_proj = nn.Linear(node_dim, 96)

    def _encode(self, ngrams: torch.Tensor, chars: torch.Tensor) -> torch.Tensor:
        if ngrams.ndim == 1:
            ngrams = ngrams.unsqueeze(0)
        if chars.ndim == 1:
            chars = chars.unsqueeze(0)
        nf = self.ngram_proj(ngrams)
        emb = self.char_embed(chars)
        seq, _ = self.gru(emb)
        pooled = seq.mean(dim=1)
        return self.fusion(torch.cat([nf, pooled], dim=-1))

    def forward(
        self,
        ngrams: torch.Tensor,
        chars: torch.Tensor,
        node_feats: torch.Tensor,
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        single = ngrams.ndim == 1
        ctx = self._encode(ngrams, chars)
        node_emb = self.node_proj(node_feats)
        link_logits = ctx @ node_emb.transpose(0, 1)
        flags = self.flag_head(ctx)
        num = self.num_head(ctx)
        if single:
            return flags.squeeze(0), link_logits.squeeze(0), num.squeeze(0)
        return flags, link_logits, num


class HybridBinder(nn.Module):
    """Нейросетевое связывание клауз с узлами комнат/стен поверх типизированных правил."""

    def __init__(self, buckets: int = NGRAM_BUCKETS, node_dim: int = NODE_FEAT_DIM) -> None:
        super().__init__()
        self.clause_proj = nn.Sequential(nn.Linear(buckets, 48), nn.GELU(), nn.Dropout(0.1))
        self.node_proj = nn.Sequential(nn.Linear(node_dim, 48), nn.GELU())
        self.scorer = nn.Sequential(
            nn.Linear(96, 48),
            nn.GELU(),
            nn.Linear(48, 1),
        )

    def forward(self, clause_ngrams: torch.Tensor, node_feats: torch.Tensor) -> torch.Tensor:
        single = clause_ngrams.ndim == 1
        if single:
            clause_ngrams = clause_ngrams.unsqueeze(0)
        cf = self.clause_proj(clause_ngrams)
        nf = self.node_proj(node_feats)
        bsz, n_nodes = cf.shape[0], nf.shape[0]
        c_exp = cf.unsqueeze(1).expand(bsz, n_nodes, -1)
        n_exp = nf.unsqueeze(0).expand(bsz, n_nodes, -1)
        out = self.scorer(torch.cat([c_exp, n_exp], dim=-1)).squeeze(-1)
        return out.squeeze(0) if single else out


def count_parameters(module: nn.Module) -> int:
    return sum(param.numel() for param in module.parameters())
