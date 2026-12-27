"""Полный перебор и независимые адаптеры публичных решателей."""

from fractions import Fraction
from math import inf, log, nan

import pytest

from lume.contracts import SiteProvenance
from lume.contracts.inference_core import SampleBatch
from lume.contracts.rng import make_rng
from lume.inference import (
    Certificates,
    Decision,
    DiscreteProblem,
    DPLimits,
    Edge,
    Layer,
    MassTerm,
    Region,
    SMCOptions,
    TrajectoryProblem,
    ancestral_sample,
    certify,
    run_tree_dp,
    search_trajectories,
)
from lume.rays import HeightRequest, LightStatus, RayEvent, evaluate_neighbor_uncertainty


def _rays(light, minimum):
    scale = max(light, minimum, 1)
    request = HeightRequest(
        slot_id="micro",
        provenance=SiteProvenance.GEOJSON_EXPLICIT,
        outdoor_ulx=scale,
        total_weight=scale,
        delta_ulx=1,
    )
    result = evaluate_neighbor_uncertainty([RayEvent(weight=light)], minimum, request)
    assert result.e_min_ulx == result.e_max_ulx == light
    return result.status is LightStatus.PASS


def _dp(case):
    layers = []
    prefixes = [()]
    for name in case.variable_ids:
        rows, children = [], []
        for prefix in prefixes:
            row = []
            for action, weight in enumerate(case.weights(prefix)):
                child = (*prefix, action)
                factor = case.factor(child) if len(child) == 3 else 1
                mass = weight / sum(case.weights(prefix)) * factor
                row.append(Edge(action, len(children), log(mass)))
                children.append(child)
            rows.append(tuple(row))
        layers.append(Layer(name, tuple(rows)))
        prefixes = children
    terminals = tuple(all(_rays(x, case.minimum) for x in case.light(p)) for p in prefixes)
    return run_tree_dp(DiscreteProblem(tuple(layers), 0, terminals, DPLimits(16, 512)))


def _cert(case):
    terms = []
    witnessed = False
    for path in case.paths():
        margin = min(case.light(path)) - case.minimum
        region = Region.MAX if margin < -1 else Region.MASK
        if margin >= 0:
            region = Region.EXACT if witnessed else Region.INNER
            witnessed = True
        terms.append(MassTerm(region, log(case.mass(path))))
    return certify(terms)


def test_four_lattices_against_real_dp_light_and_certificates():
    from lume.bench import micro

    assert len(micro.Case) == 4
    for case in micro.Case:
        result = _dp(case)
        cert = _cert(case)
        report = micro.verify(case, micro.Observed(result.log_z, cert), _rays)
        assert report.delta <= 1e-12
        assert cert.z_exact == pytest.approx(float(report.z), abs=1e-14)
        if case is micro.Case.IMPOSSIBLE:
            assert report.z == cert.z_plus_mask == 0 and result.log_z == -inf
        else:
            assert 0 < cert.z_minus <= float(report.z) + 1e-14
        print(case, report.z, report.delta)


def test_exact_joint_and_marginals_keep_rejected_mass_outside_z():
    from lume.bench.micro import Case, exact

    case = Case.BALANCE
    law = exact(case)
    assert len(list(case.paths())) == 16 and len(law.joint) == 12
    assert sum(law.joint.values()) == 1 and isinstance(law.z, Fraction)
    assert law.joint[0, 0, 1] * law.z == Fraction(1, 2) * Fraction(1, 3) ** 2 / 2
    for index, marginal in enumerate(law.marginals):
        assert sum(marginal.values()) == 1
        assert marginal[0] == sum(w for p, w in law.joint.items() if p[index] == 0)
    trap = exact(Case.TRAP)
    assert Case.TRAP.weights(())[0] > Case.TRAP.weights(())[1]
    assert trap.z == Fraction(1, 180) and trap.joint == {(1, 1, 3): 1}
    assert not exact(Case.IMPOSSIBLE).joint


def _bounds(lo, hi):
    return Certificates(z_minus=lo, z_exact=lo, z_plus_mask=hi, z_plus_max=hi)


def test_analytic_light_boundary_and_corrupt_solutions():
    from lume.bench import micro

    case = micro.Case.BOUNDARY
    levels = {x for p in case.paths() for x in case.light(p)}
    assert {case.minimum - 1, case.minimum} <= levels
    target = log(micro.exact(case).z)
    cert = _bounds(0, 1)
    observed = micro.Observed(target, cert)
    light = int.__ge__
    assert micro.verify(case, observed, light).delta == 0
    for bad in (nan, -inf, target + 2e-12):
        with pytest.raises(ValueError):
            micro.verify(case, micro.Observed(bad, cert), light)
    for wrong in (_bounds(0, 0.001), _bounds(1, 1), _bounds(0, 0)):
        with pytest.raises(ValueError):
            micro.verify(case, micro.Observed(target, wrong), light)
    with pytest.raises(ValueError):
        micro.verify(case, observed, int.__gt__)
    with pytest.raises(ValueError):
        micro.verify(case, micro.Observed(target, cert, True), light)


def test_zero_mass_requires_zero_dp_and_mask():
    from lume.bench import micro

    for value, maximum in ((-1000, 0), (-inf, 1)):
        with pytest.raises(ValueError):
            run = micro.Observed(value, _bounds(0, maximum))
            micro.verify(micro.Case.IMPOSSIBLE, run, int.__ge__)


def test_ancestral_joint_tv():
    from lume.bench import micro, sampling

    case = micro.Case.BALANCE
    result = _dp(case)
    report = sampling.check_tv(lambda rng: ancestral_sample(result, rng), make_rng(905))
    assert report.draws == 20_000 and report.violations == 0
    assert 0 < report.tv <= 0.02
    print(report)


def test_tv_counts_missing_and_forbidden_paths():
    from lume.bench import sampling

    point = {(1,): Fraction(1, 2), (2,): Fraction(1, 2)}
    assert sampling.tv_distance(point, {(1,): 18, (3,): 2}) == pytest.approx(0.5)
    for count, last in ((19_999, 1), (20_000, 1), (20_000, 0)):
        with pytest.raises(ValueError):
            sampling.check_tv(lambda _, c=last: dict(a=0, b=0, c=c), make_rng(1), count)


def _search(provider, rng, n, seed):
    from lume.bench import micro, sampling

    case = micro.Case.BALANCE
    problem = TrajectoryProblem(
        tuple((name,) for name in provider.variable_ids),
        lambda _name, _prefix, scores: scores,
        case.log_potential,
        _cert(case),
    )
    run = search_trajectories(provider, rng, SMCOptions(n, seed), problem)
    assert run.status is Decision.COMPLETED
    return sampling.Estimate(run.batch, tuple(s.log_mean for s in run.steps))


def test_real_smc_mse_with_recomputed_logits():
    from lume.bench import sampling

    mse = sampling.check_smc(_search)
    assert tuple(mse) == (64, 256, 1024)
    assert mse[64] > mse[256] > mse[1024] > 0
    print(mse)


def _batch(n, seed):
    return SampleBatch(
        trajectories=({"a": 0, "b": 1, "c": 2},) * n,
        log_weights=(0.0,) * n,
        ess=n,
        seed=seed,
        z_minus=0,
        z_plus_mask=1,
        z_plus_max=1,
    )


def test_analytic_smc_uses_last_log_mean_and_independent_series():
    from lume.bench import micro, sampling

    seen = set()
    target = log(micro.exact(micro.Case.BALANCE).z)

    def analytic(provider, rng, n, seed):
        assert seed not in seen and rng.random() == make_rng(seed).random()
        seen.add(seed)
        assert provider.score_step({"a": 0}) != provider.score_step({"a": 1})
        batch = _batch(n, seed)
        return sampling.Estimate(batch, (10.0, 10.0, target + 1 / n))

    mse = sampling.check_smc(analytic)
    assert len(seen) >= 12
    assert mse == pytest.approx({n: n**-2 for n in (64, 256, 1024)})


@pytest.mark.parametrize(
    ("keep", "changes", "steps"),
    [
        (False, {}, ()),
        (True, {}, (0.0,)),
        (True, {}, (0.0, 0.0, nan)),
        (True, {"ess": 0.0}, (0.0,) * 3),
        (True, {"trajectories": ()}, (0.0,) * 3),
    ],
)
def test_smc_never_discards_bad_runs(keep, changes, steps):
    from lume.bench import sampling

    def broken(_provider, _rng, n, seed):
        batch = _batch(n, seed).model_copy(update=changes) if keep else None
        return sampling.Estimate(batch, steps)

    with pytest.raises(ValueError):
        sampling.check_smc(broken)


def test_smc_rejects_flat_error():
    from lume.bench import sampling

    def constant(_provider, _rng, n, seed):
        return sampling.Estimate(_batch(n, seed), (0.0,) * 3)

    with pytest.raises(ValueError, match="MSE"):
        sampling.check_smc(constant)
