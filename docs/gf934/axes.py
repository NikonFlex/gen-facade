"""Разведочная проверка непрерывных центров. Никакого подбора эпох по VAL."""

import math

import torch
from archive import write_csv
from compare import area, hits, valid
from dev import load, rows
from torch import nn
from train import cases

from lume import contracts


def walls(plan):
    (wing,) = plan.wings
    pitch = wing.eave_height_m / wing.full_storeys
    for level in range(wing.full_storeys):
        for wall in plan.walls:
            dx = wall.end.x - wall.start.x
            dy = wall.end.y - wall.start.y
            length = math.hypot(dx, dy)
            door = next(
                (o for o in plan.openings if o.wall_id == wall.wall_id and level == 0), None
            )
            center = (door.offset_m + door.width_m / 2) / length if door else 0
            features = [
                length / 10,
                pitch / 3,
                level,
                wing.full_storeys - 1,
                dx / length,
                dy / length,
                float(door is not None),
                center,
            ]
            yield wall.wall_id, level, length, pitch, features


def regressor(inputs, outputs):
    return nn.Sequential(nn.Linear(inputs, 32), nn.Tanh(), nn.Linear(32, outputs))


def train(x, y):
    a, b = torch.tensor(x), torch.tensor(y)
    net = regressor(a.shape[1], b.shape[1])
    opt = torch.optim.Adam(net.parameters(), lr=0.01)
    for _ in range(250):
        opt.zero_grad()
        loss = nn.functional.mse_loss(net(a), b)
        loss.backward()
        opt.step()
    return net.eval()


def fit(items):
    x, y, u, v = [], [], [], []
    for item in items:
        for key, level, length, pitch, f in walls(item.plan):
            group = sorted(
                (o for o in item.windows if o.wall_id == key and int(o.sill_m / pitch) == level),
                key=lambda o: o.offset_m,
            )
            n = len(group)
            x.append(f)
            y.append([float(n)])
            for j, o in enumerate(group):
                grid = (j + 0.5) / n
                u.append([*f, n / 4, grid])
                v.append(
                    [
                        (o.offset_m + o.width_m / 2) - grid * length,
                        o.width_m,
                        o.height_m,
                        o.sill_m - level * pitch,
                    ]
                )
    return train(x, y), train(u, v)


@torch.no_grad()
def predict(plan, nets, moving):
    count, size = nets
    result = []
    for key, level, length, pitch, f in walls(plan):
        n = round(count(torch.tensor(f)).item())
        for j in range(n):
            grid = (j + 0.5) / n
            delta, w, h, sill = size(torch.tensor([*f, n / 4, grid])).tolist()
            if min(w, h) <= 0 or w > length or h > pitch:
                continue
            x = grid * length + (delta if moving else 0)
            o = contracts.PlanOpening(
                opening_id=f"pred-{len(result)}",
                wall_id=key,
                offset_m=max(0, min(length - w, x - w / 2)),
                width_m=w,
                height_m=h,
                sill_m=level * pitch + max(0, min(pitch - h, sill)),
                is_main_entrance=False,
            )
            if not any(area(o, b) > 1e-8 for b in (*plan.openings, *result)):
                result.append(o)
    return result


def main():
    torch.set_num_threads(1)
    items = cases()
    control = [load(k, s) for k, s in rows() if s == "val"]
    report = []
    for seed in range(934, 937):
        torch.manual_seed(seed)
        nets = fit(items)
        for item in control:
            for moving in (False, True):
                pred = predict(item.plan, nets, moving)
                drawing = item.plan.model_copy(update=dict(openings=(*item.plan.openings, *pred)))
                report.append(
                    dict(
                        seed=seed,
                        id=item.plan.plan_id,
                        moving=int(moving),
                        predicted=len(pred),
                        reference=len(item.windows),
                        hits=hits(pred, item.windows),
                        valid=int(valid(drawing)),
                    )
                )
    write_csv("axes.csv", report)


if __name__ == "__main__":
    main()
