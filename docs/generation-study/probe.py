"""Finite counterexamples in centimetres. No model or project data."""

from itertools import combinations, product


def intervals():
    # 6 m wall. A door occupies [480,580]. Windows have equal width 160.
    windows = {"L": (20, 180, 6), "M": (145, 305, 10), "R": (270, 430, 6)}
    for trim in (0, 10, 20, 21):
        options = {
            k: (a - trim, b + trim, value)
            for k, (a, b, value) in windows.items()
            if 0 <= a - trim and b + trim <= 480
        }
        feasible = [()]
        for n in range(1, len(options) + 1):
            for row in combinations(options, n):
                if all(options[a][1] <= options[b][0] for a, b in zip(row, row[1:], strict=False)):
                    feasible.append(row)
        best = max(feasible, key=lambda row: sum(options[k][2] for k in row))
        greedy = ()
        for k in sorted(options, key=lambda item: -options[item][2]):
            trial = tuple(sorted((*greedy, k)))
            if trial in feasible:
                greedy = trial
        print("trim", trim, "valid", len(feasible), "greedy", greedy, "joint", best)


def heads():
    # First head fixed at 220. Second window has three design alternatives.
    candidates = [(220, 0), (210, 4), (190, 6)]
    for tolerance in (15, 30, 60):
        for weight in (0, 4, 8, 16, 32):
            scores = {
                h: utility * tolerance + weight * max(0, tolerance - abs(220 - h))
                for h, utility in candidates
            }
            print(
                "radius",
                tolerance,
                "weight",
                weight,
                "heads",
                [h for h, s in scores.items() if s == max(scores.values())],
            )


def corners():
    # Two walls of the same room, two format choices on each wall.
    pairs = list(product((0, 1), repeat=2))
    for bonus in (0, 1, 2, 3, 5):
        scores = {(i, j): (7, 5)[i] + (3, 6)[j] + bonus * (i == j) for i, j in pairs}
        winners = [ij for ij, s in scores.items() if s == max(scores.values())]
        print("bonus", bonus, "best", winners, "score", max(scores.values()))


if __name__ == "__main__":
    intervals()
    heads()
    corners()
