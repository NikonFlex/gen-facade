"""Модель чувствительности до голосов. Независимые серии для порога и проверки."""

from statistics import NormalDist

import numpy

N = 10000
PEOPLE = 10
HOUSES = 15
RNG = numpy.random.default_rng(935)
NORMAL = NormalDist()
TIE = NORMAL.inv_cdf(0.6)
MASKS = {
    "all": numpy.ones((PEOPLE, HOUSES), bool),
    "short": numpy.arange(HOUSES)[None, :] < 10,
    "three": numpy.arange(HOUSES)[None, :] < 5,
    "rotate": (numpy.arange(PEOPLE)[:, None] + numpy.arange(HOUSES)) % 3 == 0,
}


def sample(sd, preference):
    # Дисперсия скрытой оценки равна единице при всех сценариях.
    rater = RNG.normal(size=(N, PEOPLE, 1))
    house = RNG.normal(size=(N, 1, HOUSES))
    noise = RNG.normal(size=(N, PEOPLE, HOUSES))
    z = sd * (rater + house) + numpy.sqrt(1 - 2 * sd**2) * noise
    shift = NORMAL.inv_cdf(preference)
    return (z + shift > TIE).astype(float) + 0.5 * (abs(z + shift) <= TIE)


def summary(scores, mask):
    selected = scores[:, numpy.broadcast_to(mask, scores.shape[1:])]
    means = selected.mean(axis=1)
    naive = 1.96 * selected.std(axis=1, ddof=1) / numpy.sqrt(selected.shape[1])
    return means, (abs(means - 0.5) > naive).mean()


def study(sd):
    calibration = sample(sd, 0.5)
    thresholds = {}
    for key, mask in MASKS.items():
        means, _ = summary(calibration, mask)
        thresholds[key] = numpy.quantile(abs(means - 0.5), 0.95, method="higher")
    for p in (0.50, 0.55, 0.60, 0.65, 0.70):
        scores = sample(sd, p)
        for key, mask in MASKS.items():
            means, naive = summary(scores, mask)
            threshold = thresholds[key]
            rate = (abs(means - 0.5) > threshold + 1e-10).mean()
            print(f"{sd},{key},{p},{means.mean():.4f},{threshold:.4f},{rate:.4f},{naive:.4f}")


if __name__ == "__main__":
    print("sd,design,latent,score,halfwidth,detection,naive")
    for spread in (0, 0.35, 0.55):
        study(spread)
