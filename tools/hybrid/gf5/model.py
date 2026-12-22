"""Воспроизводимые CPU-модели PyTorch (mlp1, mlp2) для ранжирования действий gf#782."""

from dataclasses import dataclass
from pathlib import Path

import torch
from torch import nn

from tools.hybrid.gf5.features import METHOD_FEATURES, Method

NUM_GOALS = 3
HUBER_BETA = 0.05


@dataclass(frozen=True)
class DatasetTensors:
    x: torch.Tensor
    y_gain: torch.Tensor
    y_ok: torch.Tensor


@dataclass(frozen=True)
class Normalizer:
    mean: torch.Tensor
    std: torch.Tensor
    mask: torch.Tensor | None = None

    @classmethod
    def fit(cls, x: torch.Tensor, eps: float, *, mask_constants: bool = True) -> "Normalizer":
        mean = x.mean(dim=0)
        raw_std = x.std(dim=0, unbiased=False)
        # Константные на train признаки не делим на eps, иначе сдвиг на test взорвёт масштаб.
        std = torch.where(raw_std > eps, raw_std, torch.ones_like(raw_std))
        mask = (raw_std > eps).to(x.dtype) if mask_constants else None
        return cls(mean=mean, std=std, mask=mask)

    def transform(self, x: torch.Tensor) -> torch.Tensor:
        scaled = (x - self.mean) / self.std
        return scaled if self.mask is None else scaled * self.mask


def seed_everything(seed: int) -> None:
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(1)


class SimpleMLP(nn.Module):
    """Простая MLP по базовым признакам, предсказывает ожидаемый полезный выигрыш."""

    def __init__(self, in_dim: int, hidden: list[int]) -> None:
        super().__init__()
        layers: list[nn.Module] = []
        prev = in_dim
        for width in hidden:
            layers.append(nn.Linear(prev, width))
            layers.append(nn.SiLU())
            prev = width
        layers.append(nn.Linear(prev, NUM_GOALS))
        layers.append(nn.Softplus())
        self.net = nn.Sequential(*layers)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


class MarginMLP(nn.Module):
    """Улучшенная MLP с геометрическими запасами: раздельно p(ok) и условный выигрыш."""

    def __init__(self, in_dim: int, hidden: list[int], dropout: float) -> None:
        super().__init__()
        first = hidden[0]
        self.stem = nn.Sequential(nn.Linear(in_dim, first), nn.LayerNorm(first), nn.SiLU())
        blocks: list[nn.Module] = []
        prev = first
        for width in hidden[1:]:
            blocks.append(
                nn.Sequential(
                    nn.Linear(prev, width),
                    nn.LayerNorm(width),
                    nn.SiLU(),
                    nn.Dropout(dropout),
                )
            )
            prev = width
        self.blocks = nn.ModuleList(blocks)
        self.ok_head = nn.Linear(prev, 1)
        self.gain_head = nn.Sequential(nn.Linear(prev, NUM_GOALS), nn.Softplus())

    def forward_parts(
        self,
        x: torch.Tensor,
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        h = self.stem(x)
        for block in self.blocks:
            out = block(h)
            h = h + out if out.shape == h.shape else out
        ok_logit = self.ok_head(h)
        cond_gain = self.gain_head(h)
        expected_gain = torch.sigmoid(ok_logit) * cond_gain
        return ok_logit, cond_gain, expected_gain

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        _, _, expected_gain = self.forward_parts(x)
        return expected_gain


def build_model(method: Method, in_dim: int, cfg: dict) -> nn.Module:
    if method is Method.MLP1:
        return SimpleMLP(in_dim, list(cfg["mlp1_hidden"]))
    if method is Method.MLP2:
        return MarginMLP(in_dim, list(cfg["mlp2_hidden"]), float(cfg["mlp2_dropout"]))
    raise ValueError(f"Unsupported method: {method}")


def compute_loss(
    method: Method,
    net: nn.Module,
    batch: DatasetTensors,
    cfg: dict,
) -> torch.Tensor:
    if method is Method.MLP1:
        pred = net(batch.x)
        return nn.functional.smooth_l1_loss(pred, batch.y_gain, beta=HUBER_BETA)
    if not isinstance(net, MarginMLP):
        raise TypeError("MarginMLP expected for mlp2")
    ok_logit, cond_gain, exp_gain = net.forward_parts(batch.x)
    loss_exp = nn.functional.smooth_l1_loss(exp_gain, batch.y_gain, beta=HUBER_BETA)
    loss_ok = nn.functional.binary_cross_entropy_with_logits(ok_logit.squeeze(-1), batch.y_ok)
    mask = batch.y_ok > 0.5
    if bool(mask.any()):
        loss_cond = nn.functional.smooth_l1_loss(
            cond_gain[mask], batch.y_gain[mask], beta=HUBER_BETA
        )
    else:
        loss_cond = torch.zeros((), dtype=exp_gain.dtype)
    w_ok = float(cfg["aux_ok_weight"])
    w_cond = float(cfg["aux_cond_weight"])
    return loss_exp + w_ok * loss_ok + w_cond * loss_cond


@dataclass(frozen=True)
class TrainSplit:
    train: DatasetTensors
    dev: DatasetTensors


@dataclass(frozen=True)
class EpochContext:
    method: Method
    net: nn.Module
    opt: torch.optim.Optimizer
    cfg: dict


def _step_epoch(ctx: EpochContext, train_data: DatasetTensors) -> None:
    ctx.net.train()
    perm = torch.randperm(len(train_data.x))
    batch_size = int(ctx.cfg["batch_size"])
    grad_clip = float(ctx.cfg["grad_clip"])
    for idx in perm.split(batch_size):
        sub = DatasetTensors(train_data.x[idx], train_data.y_gain[idx], train_data.y_ok[idx])
        loss = compute_loss(ctx.method, ctx.net, sub, ctx.cfg)
        ctx.opt.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(ctx.net.parameters(), grad_clip)
        ctx.opt.step()


def _eval_loss(
    method: Method,
    net: nn.Module,
    data: DatasetTensors,
    cfg: dict,
) -> float:
    net.eval()
    with torch.no_grad():
        return float(compute_loss(method, net, data, cfg).item())


def _clone_state(net: nn.Module) -> dict[str, torch.Tensor]:
    return {k: v.detach().cpu().clone() for k, v in net.state_dict().items()}


def _fit_loop(
    method: Method,
    net: nn.Module,
    splits: TrainSplit,
    cfg: dict,
) -> tuple[int, float, dict[str, torch.Tensor]]:
    opt = torch.optim.AdamW(
        net.parameters(),
        lr=float(cfg["lr"]),
        weight_decay=float(cfg["weight_decay"]),
    )
    ctx = EpochContext(method=method, net=net, opt=opt, cfg=cfg)
    best_dev, best_epoch, stale = float("inf"), 0, 0
    best_state = _clone_state(net)
    for epoch in range(1, int(cfg["epochs"]) + 1):
        _step_epoch(ctx, splits.train)
        dev_loss = _eval_loss(method, net, splits.dev, cfg)
        if dev_loss < best_dev:
            best_dev, best_epoch, stale = dev_loss, epoch, 0
            best_state = _clone_state(net)
        else:
            stale += 1
            if stale >= int(cfg["patience"]):
                break
    return best_epoch, best_dev, best_state


def train_one_seed(
    method: Method,
    splits: TrainSplit,
    seed: int,
    cfg: dict,
) -> dict:
    seed_everything(seed)
    # Reproduce the frozen 431/441 pilot. Its checkpoints carry only mean and std.
    norm = Normalizer.fit(splits.train.x, float(cfg["norm_eps"]), mask_constants=False)
    tr_x = norm.transform(splits.train.x)
    dv_x = norm.transform(splits.dev.x)
    norm_splits = TrainSplit(
        train=DatasetTensors(tr_x, splits.train.y_gain, splits.train.y_ok),
        dev=DatasetTensors(dv_x, splits.dev.y_gain, splits.dev.y_ok),
    )
    net = build_model(method, splits.train.x.shape[1], cfg)
    best_epoch, best_dev, best_state = _fit_loop(method, net, norm_splits, cfg)
    net.load_state_dict(best_state)
    final_train = _eval_loss(method, net, norm_splits.train, cfg)
    return {
        "method": method.value,
        "feature_set": METHOD_FEATURES[method].value,
        "seed": seed,
        "in_dim": int(splits.train.x.shape[1]),
        "best_epoch": best_epoch,
        "best_dev_loss": best_dev,
        "train_loss": final_train,
        "mean": norm.mean,
        "std": norm.std,
        "weights": best_state,
    }


def save_checkpoint(state: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(state, path)


def predict_ensemble(
    method: Method,
    checkpoints: list[Path],
    x_raw: torch.Tensor,
    cfg: dict,
) -> torch.Tensor:
    preds = []
    for ckpt_path in checkpoints:
        state = torch.load(ckpt_path, map_location="cpu", weights_only=True)
        norm = Normalizer(mean=state["mean"], std=state["std"])
        net = build_model(method, int(state["in_dim"]), cfg)
        net.load_state_dict(state["weights"])
        net.eval()
        with torch.no_grad():
            preds.append(net(norm.transform(x_raw)))
    return torch.stack(preds, dim=0).mean(dim=0)
