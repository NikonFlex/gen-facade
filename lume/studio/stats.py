"""Два участника. ДИ условен на решающих голосах, ничьи входят в модель Дэвидсона."""

from math import exp, lgamma, log, log1p, sqrt


def _lower(k: int, n: int) -> float:
    # Инверсия правого биномиального хвоста для границы Клоппера–Пирсона.
    lo, hi = 0.0, float(k > 0)
    weights = (
        [lgamma(n + 1) - lgamma(j + 1) - lgamma(n - j + 1) for j in range(k, n + 1)] if k else []
    )
    for _ in range(48):
        p = (lo + hi) / 2
        tail = sum(exp(w + j * log(p) + (n - j) * log1p(-p)) for j, w in enumerate(weights, k))
        if tail < 0.025:
            lo = p
        else:
            hi = p
    return lo


def summary(left: int, right: int, tie: int) -> str:
    n = left + right
    strength = f"{left / n:.3f}" if n else "—"
    nu = f"{tie / sqrt(left * right):.3f}" if left * right else "не определён"
    return (
        f"Дэвидсон · сила A / (A + B) = {strength} · ν ничьих = {nu}"
        f"<p>95% ДИ Клоппера–Пирсона для A без ничьих "
        f"[{_lower(left, n):.3f}, {1 - _lower(right, n):.3f}]</p>"
    )
