"""PyTorch Graph2DSL (~1.05M params): батчевый граф-трансформер и декодер 12 полей DSL."""

import math
from typing import Any

import torch
from torch import nn
from torch.nn import functional

from tools.hybrid.gf861.v3 import policy_dsl, policy_graph


class GraphEncoderLayer(nn.Module):
    """Батчевый self-attention над графом комнат с bias по матрице отношений."""

    def __init__(self, d_model: int, n_heads: int, d_ff: int, dropout: float) -> None:
        super().__init__()
        self.d_model = d_model
        self.n_heads = n_heads
        self.head_dim = d_model // n_heads
        self.norm1 = nn.LayerNorm(d_model)
        self.qkv = nn.Linear(d_model, d_model * 3)
        self.out_proj = nn.Linear(d_model, d_model)
        self.rel_proj = nn.Linear(policy_graph.REL_DIM, n_heads, bias=False)
        self.norm2 = nn.LayerNorm(d_model)
        self.ffn = nn.Sequential(
            nn.Linear(d_model, d_ff),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(d_ff, d_model),
        )
        self.drop = nn.Dropout(dropout)

    def forward(
        self,
        x: torch.Tensor,
        rel: torch.Tensor,
        room_pad: torch.Tensor,
    ) -> torch.Tensor:
        # x: [B, R, D], rel: [B, R, R, REL_DIM], room_pad: [B, R] (True = pad)
        bsz, n_rooms, _ = x.shape
        h = self.norm1(x)
        qkv = self.qkv(h).view(bsz, n_rooms, 3, self.n_heads, self.head_dim)
        q = qkv[:, :, 0].transpose(1, 2)
        k = qkv[:, :, 1].transpose(1, 2)
        v = qkv[:, :, 2].transpose(1, 2)
        scores = torch.matmul(q, k.transpose(-2, -1)) / math.sqrt(self.head_dim)
        bias = self.rel_proj(rel).permute(0, 3, 1, 2)
        scores = scores + bias
        scores = scores.masked_fill(room_pad[:, None, None, :], -1e9)
        attn = self.drop(functional.softmax(scores, dim=-1))
        ctx = torch.matmul(attn, v).transpose(1, 2).contiguous().view(bsz, n_rooms, self.d_model)
        x = x + self.drop(self.out_proj(ctx))
        x = x + self.drop(self.ffn(self.norm2(x)))
        return x.masked_fill(room_pad.unsqueeze(-1), 0.0)


class CausalDecoderLayer(nn.Module):
    """Батчевый слой авторегрессионного декодера с cross-attention на узлы комнат."""

    def __init__(self, d_model: int, n_heads: int, d_ff: int, dropout: float) -> None:
        super().__init__()
        self.d_model = d_model
        self.n_heads = n_heads
        self.head_dim = d_model // n_heads
        self.norm1 = nn.LayerNorm(d_model)
        self.self_qkv = nn.Linear(d_model, d_model * 3)
        self.self_out = nn.Linear(d_model, d_model)
        self.norm2 = nn.LayerNorm(d_model)
        self.cross_q = nn.Linear(d_model, d_model)
        self.cross_kv = nn.Linear(d_model, d_model * 2)
        self.cross_out = nn.Linear(d_model, d_model)
        self.norm3 = nn.LayerNorm(d_model)
        self.ffn = nn.Sequential(
            nn.Linear(d_model, d_ff),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(d_ff, d_model),
        )
        self.drop = nn.Dropout(dropout)

    def _mha(
        self,
        q: torch.Tensor,
        k: torch.Tensor,
        v: torch.Tensor,
        *,
        causal: bool = False,
        key_pad: torch.Tensor | None = None,
    ) -> torch.Tensor:
        bsz, t_q, _ = q.shape
        t_k = k.shape[1]
        qh = q.view(bsz, t_q, self.n_heads, self.head_dim).transpose(1, 2)
        kh = k.view(bsz, t_k, self.n_heads, self.head_dim).transpose(1, 2)
        vh = v.view(bsz, t_k, self.n_heads, self.head_dim).transpose(1, 2)
        scores = torch.matmul(qh, kh.transpose(-2, -1)) / math.sqrt(self.head_dim)
        if causal:
            mask = torch.triu(torch.ones((t_q, t_k), dtype=torch.bool, device=q.device), diagonal=1)
            scores = scores.masked_fill(mask[None, None, :, :], -1e9)
        if key_pad is not None:
            scores = scores.masked_fill(key_pad[:, None, None, :], -1e9)
        attn = self.drop(functional.softmax(scores, dim=-1))
        return torch.matmul(attn, vh).transpose(1, 2).contiguous().view(bsz, t_q, self.d_model)

    def forward(
        self,
        x: torch.Tensor,
        mem: torch.Tensor,
        mem_pad: torch.Tensor,
    ) -> torch.Tensor:
        h = self.norm1(x)
        q, k, v = self.self_qkv(h).chunk(3, dim=-1)
        x = x + self.drop(self.self_out(self._mha(q, k, v, causal=True)))
        h2 = self.norm2(x)
        ck, cv = self.cross_kv(mem).chunk(2, dim=-1)
        cross = self._mha(self.cross_q(h2), ck, cv, key_pad=mem_pad)
        x = x + self.drop(self.cross_out(cross))
        return x + self.drop(self.ffn(self.norm3(x)))


def _masked_sample_idx(
    logits: torch.Tensor,
    masks: list[list[bool]],
    temperatures: torch.Tensor,
    rng: torch.Generator,
) -> list[int]:
    mask_t = torch.tensor(masks, dtype=torch.bool, device=logits.device)
    masked = logits.masked_fill(~mask_t, -1e9)
    out: list[int] = []
    for row_idx in range(logits.shape[0]):
        temp = float(temperatures[row_idx].item())
        row = masked[row_idx]
        if temp <= 1e-4:
            out.append(int(torch.argmax(row).item()))
            continue
        probs = functional.softmax(row / temp, dim=-1)
        if not torch.isfinite(probs).all() or float(probs.sum().item()) <= 0.0:
            out.append(int(torch.argmax(row).item()))
        else:
            out.append(int(torch.multinomial(probs, 1, generator=rng).item()))
    return out


class Graph2DSL(nn.Module):
    """Графовый кодировщик комнат + батчевый авторегрессионный декодер DSL."""

    def __init__(
        self,
        vocab: policy_dsl.Vocab,
        d_model: int = 128,
        n_heads: int = 4,
        d_ff: int = 384,
        enc_layers: int = 3,
        dec_layers: int = 2,
        dropout: float = 0.1,
    ) -> None:
        super().__init__()
        self.vocab = vocab
        self.d_model = d_model
        self.room_in = nn.Linear(policy_graph.ROOM_FEAT_DIM, d_model)
        self.encoder = nn.ModuleList(
            [GraphEncoderLayer(d_model, n_heads, d_ff, dropout) for _ in range(enc_layers)]
        )
        self.global_proj = nn.Linear(policy_graph.GLOBAL_FEAT_DIM, d_model)
        self.intent_proj = nn.Linear(7, d_model)
        self.niche_emb = nn.Embedding(9, d_model)
        self.step_emb = nn.Embedding(len(policy_dsl.CAT_FIELDS) + policy_dsl.MAX_OPS + 1, d_model)
        self.field_embs = nn.ModuleDict(
            {f: nn.Embedding(vocab.field_size(f), d_model) for f in policy_dsl.CAT_FIELDS}
        )
        self.field_heads = nn.ModuleDict(
            {f: nn.Linear(d_model, vocab.field_size(f)) for f in policy_dsl.CAT_FIELDS}
        )
        self.decoder = nn.ModuleList(
            [CausalDecoderLayer(d_model, n_heads, d_ff, dropout) for _ in range(dec_layers)]
        )
        self.dec_norm = nn.LayerNorm(d_model)
        self.win_proj = nn.Linear(policy_graph.WIN_FEAT_DIM, d_model)
        self.op_type_emb = nn.Embedding(len(policy_dsl.OP_ACTIONS), d_model)
        self.stop_vec = nn.Parameter(torch.randn(d_model) * 0.02)
        self.op_query = nn.Linear(d_model, d_model)
        self.op_key = nn.Linear(d_model, d_model)

    def encode_rooms(
        self,
        room_feats: torch.Tensor,
        rel_bias: torch.Tensor,
        room_pad: torch.Tensor,
    ) -> tuple[torch.Tensor, torch.Tensor]:
        mem = self.room_in(room_feats)
        for layer in self.encoder:
            mem = layer(mem, rel_bias, room_pad)
        valid = (~room_pad).float().unsqueeze(-1)
        pooled = (mem * valid).sum(dim=1) / valid.sum(dim=1).clamp(min=1.0)
        return mem, pooled

    def _run_decoder(
        self,
        tokens: torch.Tensor,
        mem: torch.Tensor,
        mem_pad: torch.Tensor,
    ) -> torch.Tensor:
        seq_len = tokens.shape[1]
        pos = torch.arange(seq_len, dtype=torch.long, device=tokens.device)
        x = tokens + self.step_emb(pos).unsqueeze(0)
        for layer in self.decoder:
            x = layer(x, mem, mem_pad)
        return self.dec_norm(x)

    def _raw_op_table(
        self,
        mem: torch.Tensor,
        win_feats: torch.Tensor,
        win_room_idx: torch.Tensor,
    ) -> torch.Tensor:
        bsz = mem.shape[0]
        stop = self.stop_vec.view(1, 1, self.d_model).expand(bsz, 1, self.d_model)
        n_wins = win_feats.shape[1]
        if n_wins == 0:
            return stop
        batch_idx = torch.arange(bsz, device=mem.device).unsqueeze(1)
        room_h = mem[batch_idx, win_room_idx]
        win_h = room_h + self.win_proj(win_feats)
        n_act = len(policy_dsl.OP_ACTIONS)
        expanded = win_h.unsqueeze(2).expand(bsz, n_wins, n_act, self.d_model)
        act_e = self.op_type_emb.weight.view(1, 1, n_act, self.d_model)
        cand = (expanded + act_e).reshape(bsz, n_wins * n_act, self.d_model)
        return torch.cat([stop, cand], dim=1)

    def forward_batch(self, batch: dict[str, Any]) -> tuple[torch.Tensor, float]:
        """Один векторизованный forward/loss сразу на весь minibatch."""
        room_pad = batch["room_pad"]
        mem, pooled = self.encode_rooms(batch["room_feats"], batch["rel_bias"], room_pad)
        ctx = (
            pooled
            + self.global_proj(batch["global_feats"])
            + self.intent_proj(batch["intent"])
            + self.niche_emb(batch["niche"])
        )
        raw_ops = self._raw_op_table(mem, batch["win_feats"], batch["win_room_idx"])
        op_keys = self.op_key(raw_ops)

        token_list = [ctx.unsqueeze(1)]
        for field in policy_dsl.CAT_FIELDS:
            token_list.append(self.field_embs[field](batch["cat_targets"][field]).unsqueeze(1))
        op_targets = batch["op_targets"]
        s_max = op_targets.shape[1]
        if s_max > 1:
            bsz = mem.shape[0]
            batch_idx = torch.arange(bsz, device=mem.device).unsqueeze(1)
            prev_op_vecs = raw_ops[batch_idx, op_targets[:, :-1]]
            token_list.append(prev_op_vecs)

        tokens = torch.cat(token_list, dim=1)
        hidden = self._run_decoder(tokens, mem, room_pad)

        bsz = mem.shape[0]
        per_ex_sum = torch.zeros(bsz, dtype=torch.float32, device=mem.device)
        per_ex_cnt = torch.zeros(bsz, dtype=torch.float32, device=mem.device)
        for pos_idx, field in enumerate(policy_dsl.CAT_FIELDS):
            logits = self.field_heads[field](hidden[:, pos_idx, :])
            masked = logits.masked_fill(~batch["cat_masks"][field], -1e9)
            loss_vec = functional.cross_entropy(
                masked, batch["cat_targets"][field], reduction="none"
            )
            per_ex_sum = per_ex_sum + loss_vec
            per_ex_cnt = per_ex_cnt + 1.0

        op_start = len(policy_dsl.CAT_FIELDS)
        op_valid = batch["op_valid"]
        op_masks = batch["op_masks"]
        for s in range(s_max):
            q = self.op_query(hidden[:, op_start + s, :]).unsqueeze(-1)
            logits = torch.bmm(op_keys, q).squeeze(-1) / math.sqrt(self.d_model)
            masked = logits.masked_fill(~op_masks[:, s, :], -1e9)
            loss_vec = functional.cross_entropy(masked, op_targets[:, s], reduction="none")
            v = op_valid[:, s].float()
            per_ex_sum = per_ex_sum + loss_vec * v
            per_ex_cnt = per_ex_cnt + v

        per_ex = per_ex_sum / per_ex_cnt.clamp(min=1.0)
        weights = batch["weights"]
        total = (per_ex * weights).sum() / weights.sum().clamp(min=1e-8)
        return total, float(total.detach().item())

    def _op_step_masks(
        self,
        states: list[policy_dsl.OpState],
        base_wins: list[dict[str, Any]],
    ) -> tuple[list[list[bool]], list[dict[int, policy_dsl.OpCandidate]]]:
        n_act = len(policy_dsl.OP_ACTIONS)
        all_masks: list[list[bool]] = []
        all_cands: list[dict[int, policy_dsl.OpCandidate]] = []
        for state in states:
            elig = state.eligible_map(base_wins)
            mask = [True]
            cands: dict[int, policy_dsl.OpCandidate] = {}
            for w_i, bw in enumerate(base_wins):
                for a_i, act in enumerate(policy_dsl.OP_ACTIONS):
                    flat_idx = 1 + w_i * n_act + a_i
                    key = (bw["room"], bw["floor"], bw["wall"], bw["ordinal"], act)
                    cand = elig.get(key)
                    mask.append(cand is not None)
                    if cand is not None:
                        cands[flat_idx] = cand
            all_masks.append(mask)
            all_cands.append(cands)
        return all_masks, all_cands

    def _sample_ops_batch(
        self,
        graph: dict[str, Any],
        enc: dict[str, Any],
        mem: torch.Tensor,
        room_pad: torch.Tensor,
        tokens: torch.Tensor,
        temperatures: torch.Tensor,
        rng: torch.Generator,
        max_ops: int,
    ) -> list[list[dict[str, Any]]]:
        bsz = mem.shape[0]
        base_wins = enc["windows"]
        ops_out: list[list[dict[str, Any]]] = [[] for _ in range(bsz)]
        steps = max(0, min(max_ops, policy_dsl.MAX_OPS))
        if not base_wins or steps == 0:
            return ops_out
        states = [policy_dsl.OpState.from_graph(graph) for _ in range(bsz)]
        active = [True] * bsz
        win_feats = enc["win_feats"].unsqueeze(0).expand(bsz, -1, -1)
        win_room_idx = enc["win_room_idx"].unsqueeze(0).expand(bsz, -1)
        raw_ops = self._raw_op_table(mem, win_feats, win_room_idx)
        op_keys = self.op_key(raw_ops)
        for _ in range(steps):
            if not any(active):
                break
            all_masks, all_cands = self._op_step_masks(states, base_wins)
            hidden = self._run_decoder(tokens, mem, room_pad)[:, -1, :]
            q = self.op_query(hidden).unsqueeze(-1)
            logits = torch.bmm(op_keys, q).squeeze(-1) / math.sqrt(self.d_model)
            picks = _masked_sample_idx(logits, all_masks, temperatures, rng)
            next_idx: list[int] = []
            for b in range(bsz):
                pick = picks[b] if active[b] and all_cands[b] else 0
                if pick == 0:
                    active[b] = False
                else:
                    cand = all_cands[b][pick]
                    ops_out[b].append(cand.to_dict())
                    states[b].apply(cand)
                next_idx.append(pick)
            batch_idx = torch.arange(bsz, device=mem.device)
            next_vec = raw_ops[batch_idx, torch.tensor(next_idx, device=mem.device)].unsqueeze(1)
            tokens = torch.cat([tokens, next_vec], dim=1)
        return ops_out

    def sample_batch(
        self,
        graph: dict[str, Any],
        enc: dict[str, Any],
        intent_list: list[float],
        niches: list[int],
        temperatures: list[float],
        rng: torch.Generator,
        *,
        apply_intent_masks: bool = True,
        max_ops: int = 1,
    ) -> list[dict[str, Any]]:
        """Генерирует сразу батч DSL (например 9 или 36) одним графовым кодированием."""
        bsz = len(niches)
        rf = enc["room_feats"].unsqueeze(0)
        rb = enc["rel_bias"].unsqueeze(0)
        rpad_one = torch.zeros((1, rf.shape[1]), dtype=torch.bool)
        mem_one, pooled_one = self.encode_rooms(rf, rb, rpad_one)
        mem = mem_one.expand(bsz, -1, -1)
        room_pad = rpad_one.expand(bsz, -1)
        gf = enc["global_feats"].unsqueeze(0).expand(bsz, -1)
        intent_t = torch.tensor(intent_list, dtype=torch.float32).unsqueeze(0).expand(bsz, -1)
        niche_t = torch.tensor(niches, dtype=torch.long)
        temp_t = torch.tensor(temperatures, dtype=torch.float32)

        ctx = (
            pooled_one.expand(bsz, -1)
            + self.global_proj(gf)
            + self.intent_proj(intent_t)
            + self.niche_emb(niche_t)
        )
        tokens = ctx.unsqueeze(1)
        chosen: dict[str, list[Any]] = {}
        finish_mask_one = policy_dsl.mask_finish(self.vocab, graph)
        for field in policy_dsl.CAT_FIELDS:
            hidden = self._run_decoder(tokens, mem, room_pad)[:, -1, :]
            logits = self.field_heads[field](hidden)
            masks: list[list[bool]] = []
            for b in range(bsz):
                if field == policy_dsl.Field.FINISH:
                    m = list(finish_mask_one)
                elif field == "order":
                    m = policy_dsl.mask_order(self.vocab, chosen["roof"][b])
                elif field == "bands":
                    m = policy_dsl.mask_band_template(self.vocab, graph, chosen["finish"][b])
                else:
                    m = [True] * self.vocab.field_size(field)
                if apply_intent_masks:
                    m = policy_dsl.apply_intent_mask(field, m, self.vocab, intent_list)
                masks.append(m)
            idxs = _masked_sample_idx(logits, masks, temp_t, rng)
            choices = self.vocab.choices(field)
            chosen[field] = [choices[i] for i in idxs]
            emb = self.field_embs[field](torch.tensor(idxs, dtype=torch.long)).unsqueeze(1)
            tokens = torch.cat([tokens, emb], dim=1)

        ops_list = self._sample_ops_batch(graph, enc, mem, room_pad, tokens, temp_t, rng, max_ops)
        results: list[dict[str, Any]] = []
        for b in range(bsz):
            bands = policy_dsl.materialize_bands(
                chosen["bands"][b], graph, chosen["finish"][b], chosen["secondary"][b]
            )
            results.append(
                {
                    "style": int(chosen["style"][b]),
                    "roof": str(chosen["roof"][b]),
                    "material": str(chosen["material"][b]),
                    "secondary": str(chosen["secondary"][b]),
                    "finish": str(chosen["finish"][b]),
                    "bands": bands,
                    "decor": list(chosen["decor"][b]),
                    "composition": str(chosen["composition"][b]),
                    "rhythm": str(chosen["rhythm"][b]),
                    "profile": str(chosen["profile"][b]),
                    "order": str(chosen["order"][b]),
                    "ops": ops_list[b],
                }
            )
        return results
