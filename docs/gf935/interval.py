"""Проверка рабочего интервала при полном перекрёстном дизайне без пропусков."""

import numpy
from simulate import HOUSES, PEOPLE, sample

RNG = numpy.random.default_rng(1284)
REPS = 999


def weights(n):
    return RNG.multinomial(n, [1 / n] * n, size=REPS) / n


def intervals(scores):
    means = []
    for batch in numpy.array_split(scores, 40):
        people = numpy.hstack((weights(5), weights(5))) / 2
        houses = weights(HOUSES)
        # Одни веса на пакет симуляций. Независимые выборки строк и столбцов.
        means.append(((people @ batch) * houses).sum(axis=2))
    values = numpy.vstack(means)
    return numpy.quantile(values, [0.025, 0.975], axis=1)


if __name__ == "__main__":
    print("sd,latent,detection,median_width")
    for sd in (0, 0.35, 0.55):
        for p in (0.5, 0.6, 0.65, 0.7):
            panel = sample(sd, p)[:2000]
            if PEOPLE != 10:
                raise ValueError("Разбиение рассчитано на 5+5")
            low, high = intervals(panel)
            rate = ((low > 0.5 + 1e-10) | (high < 0.5 - 1e-10)).mean()
            print(f"{sd},{p},{rate:.4f},{numpy.median(high - low):.4f}")
