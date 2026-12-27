"""Микростенд gf#887. Все эталоны вычисляются независимо от алгоритмов ядра."""

from collections import Counter
from dataclasses import replace
from fractions import Fraction
from itertools import product
from math import exp, inf, log, nan, prod
from statistics import mean

import pytest
from hypothesis import given, settings, strategies

from lume.contracts.inference_core import SampleBatch
from lume.contracts.rng import make_rng


def _rico_api(symbol):
    from lume import inference

    if not hasattr(inference, symbol):
        pytest.fail(f"gf887 missing lume.inference.{symbol}")
    return inference


class _RicoTape:
    def __init__(self, values):
        self.values = iter(values)

    def random(self):
        return next(self.values)


_RICO_FACTORS = ((2, 1, 100), (1, 3), (2, 5), (3, 1))


def _rico_words(start, count):
    factors = _RICO_FACTORS[start:]
    return {
        word: prod(Fraction(row[a], sum(row)) for row, a in zip(factors, word, strict=True))
        for word in product(*(range(len(row)) for row in factors))
        if count + sum(word) == 1
    }


def _rico_trap(api):
    layers = []
    for i, factors in enumerate(_RICO_FACTORS):
        rows = tuple(
            tuple(api.Edge(a, min(s + a, 2), log(w / sum(factors))) for a, w in enumerate(factors))
            for s in range(3)
        )
        layers.append(api.Layer(str(i), rows))
    return api.DiscreteProblem(tuple(layers), 0, (False, True, False), api.DPLimits(3, 120))


def test_rico_backward_every_separator_and_ancestral_tv():
    api = _rico_api("ancestral_sample")
    result = api.run_tree_dp(_rico_trap(api))
    for i in range(5):
        for s in range(3):
            mass = sum(_rico_words(i, s).values())
            actual = result.backward[i][s]
            if mass:
                assert abs(actual - log(mass)) <= 1e-12
            else:
                assert actual == -inf
    words = _rico_words(0, 0)
    z = sum(words.values())
    assert abs(result.log_z - log(z)) <= 1e-12
    rng = make_rng(887)
    draws = Counter(tuple(api.ancestral_sample(result, rng).values()) for _ in range(20_000))
    assert draws.keys() == words.keys()
    distance = sum(abs(draws[w] / 20_000 - p / z) for w, p in words.items()) / 2
    assert distance <= 0.02


def test_rico_extreme_log_mass_and_dead_rows():
    api = _rico_api("run_tree_dp")
    edges = (api.Edge(7, 0, 1200), api.Edge(9, 0, 1200), api.Edge(1, 0, -inf))
    layer = api.Layer("v", (edges, ()))
    problem = api.DiscreteProblem((layer,), 0, (True,), api.DPLimits(2, 24))
    result = api.run_tree_dp(problem)
    assert abs(result.log_z - 1200 - log(2)) < 1e-12
    assert api.ancestral_sample(result, _RicoTape([0.5])) == {"v": 9}
    for empty in (replace(problem, initial=1), replace(problem, terminals=(False,))):
        dead = api.run_tree_dp(empty)
        assert dead.log_z == -inf
        with pytest.raises(ValueError):
            api.ancestral_sample(dead, _RicoTape([]))
    unit = api.run_tree_dp(replace(problem, layers=()))
    assert unit.log_z == 0 and api.ancestral_sample(unit, _RicoTape([])) == {}


def test_rico_integer_threshold_single_unit():
    api = _rico_api("run_tree_dp")
    threshold = 150_000_000
    for amount in (threshold - 1, threshold, threshold + 1):
        passed = amount * 10**8 >= threshold * 10**8
        edge = api.Edge(0, int(passed), -1000.0)
        layer = api.Layer("a", ((edge,),))
        task = api.DiscreteProblem((layer,), 0, (False, True), api.DPLimits(2, 24))
        expected = Fraction(amount, 10**6) >= 150
        assert api.run_tree_dp(task).log_z == (-1000 if expected else -inf)


def test_rico_memory_and_width_checked_before_expansion():
    api = _rico_api("DPLimits")

    class UntouchableRows(tuple):
        def __iter__(self):
            pytest.fail("visited a row before preflight")

        def __len__(self):
            return 10**9

    huge = api.Layer("stress", UntouchableRows())
    problem = replace(_rico_trap(api), layers=(huge,))
    for limits in (api.DPLimits(100, 10**11), api.DPLimits(10**9, 8 * 10**9)):
        with pytest.raises(MemoryError):
            api.run_tree_dp(replace(problem, limits=limits))
    trap = _rico_trap(api)
    with pytest.raises(MemoryError):
        api.run_tree_dp(replace(trap, limits=api.DPLimits(3, 119)))


def test_rico_invalid_separator_graph():
    api = _rico_api("DiscreteProblem")
    trap = _rico_trap(api)
    edge = api.Edge(0, 0, 0.0)
    for row in ((edge, edge), (api.Edge(2, -1, 0),), (api.Edge(1, 0, nan),)):
        with pytest.raises(ValueError):
            api.run_tree_dp(replace(trap, layers=(api.Layer("bad", (row,)),)))
    with pytest.raises(ValueError):
        api.run_tree_dp(replace(trap, initial=-1))
    with pytest.raises(ValueError):
        api.run_tree_dp(replace(trap, layers=trap.layers * 2, limits=api.DPLimits(3, 1000)))
    with pytest.raises(ValueError):
        api.ancestral_sample(api.run_tree_dp(trap), _RicoTape([1.0]))


def _rico_identity(name, prefix, logits):
    assert name not in prefix
    return logits


def _rico_flat(step, path):
    assert len(path) >= step
    return 0.0


class _RicoTokens:
    variable_ids = ("x", "y", "z")

    def __init__(self, size=1):
        self.size = size
        self.calls = []

    def score_step(self, assignments):
        self.calls.append(dict(assignments))
        return {"x": (0.0,) * self.size, "y": (0.0,), "z": (0.0,)}


def _rico_problem(api, potential=_rico_flat):
    terms = [api.MassTerm(api.Region.MASK, log(0.42)), api.MassTerm(api.Region.MAX, log(0.73))]
    groups = tuple((name,) for name in _RicoTokens.variable_ids)
    return api.TrajectoryProblem(groups, _rico_identity, potential, api.certify(terms))


@pytest.mark.parametrize("survivors", [20, 32])
def test_rico_systematic_indices_and_strict_threshold(survivors):
    api = _rico_api("search_trajectories")

    def potential(step, path):
        return -inf if step >= 2 and path["x"] >= survivors else 0.0

    seed = 449
    offset = make_rng(seed).random()
    tape = [(i + 0.5) / 64 for i in range(64)] + [0.0] * 64 + [offset] + [0.0] * 64
    provider = _RicoTokens(64)
    task = _rico_problem(api, potential)
    outcome = api.search_trajectories(provider, _RicoTape(tape), api.SMCOptions(64, seed), task)
    first, second, last = outcome.steps
    assert first.ess == 64 and second.ess == survivors
    assert second.log_mean == pytest.approx(log(survivors / 64))
    batch = outcome.batch
    if survivors < 32:
        indices = tuple(int((i + offset) * survivors / 64) for i in range(64))
        assert second.ancestors == indices
        assert tuple(p["x"] for p in batch.trajectories) == indices
        assert batch.log_weights == pytest.approx([log(survivors / 64)] * 64)
        assert batch.ess == last.ess == 64
    else:
        assert not second.ancestors and not last.ancestors
        assert batch.ess == 32
        assert batch.log_weights == (0.0,) * 32 + (-inf,) * 32


def test_rico_twist_proposal_correction_and_prefix():
    api = _rico_api("run_trajectory_smc")

    def proposal(name, prefix, scores):
        assert len(prefix) == _RicoTokens.variable_ids.index(name)
        return (0.0, log(3)) if not prefix else scores

    def twist(step, path):
        return step * 2.0 if step < 3 else log(2 + path["x"])

    provider = _RicoTokens(2)
    cert = api.certify([api.MassTerm(api.Region.EXACT, log(2.5))])
    problem = replace(_rico_problem(api, twist), proposal=proposal, certificates=cert)
    options = api.SMCOptions(2, 17)
    batch = api.run_trajectory_smc(provider, _RicoTape([0, 0.8] + [0] * 4), options, problem)
    assert isinstance(batch, SampleBatch) and batch.seed == 17
    assert provider.calls == [{}, {}, {"x": 0}, {"x": 1}, {"x": 0, "y": 0}, {"x": 1, "y": 0}]
    assert batch.log_weights == pytest.approx((log(4), log(2)))
    assert batch.ess == pytest.approx(36 / 20)
    assert batch.trajectories == ({"x": 0, "y": 0, "z": 0}, {"x": 1, "y": 0, "z": 0})
    assert (batch.z_minus, batch.z_plus_mask, batch.z_plus_max) == pytest.approx((0, 2.5, 2.5))


_RICO_GROUPS = (("u", "v"), ("a", "b"), ("c", "d", "e", "f"))


class _RicoPaired:
    variable_ids = tuple("uvabcdef")

    def score_step(self, assignments):
        if not assignments:
            return dict.fromkeys(_RICO_GROUPS[0], (0.0, 0.0))
        parents = ("u", "v") if len(assignments) == 2 else ("a", "b", "a", "b")
        children = _RICO_GROUPS[1] if len(assignments) == 2 else _RICO_GROUPS[2]
        return {
            child: ((log(3), 0.0), (0.0, log(3)))[assignments[parent]]
            for child, parent in zip(children, parents, strict=True)
        }


def _rico_joint_factor(word):
    u, v, a, b, c, d, e, f = word
    equalities = (u == a, v == b, a == c, b == d, a == e, b == f)
    prob = Fraction(3 ** sum(equalities), 4**7)
    return prob * (1 + 2 * (u == c == e and v == d == f))


def test_rico_log_z_mse_against_exact_pairs():
    api = _rico_api("SMCOptions")

    def reward(step, p):
        if step < 3:
            return 0.0
        both = p["u"] == p["c"] == p["e"] and p["v"] == p["d"] == p["f"]
        return log(3) if both else 0.0

    z = sum(_rico_joint_factor(w) for w in product(range(2), repeat=8))
    cert = api.certify([api.MassTerm(api.Region.INNER, log(z))])
    model = api.TrajectoryProblem(_RICO_GROUPS, _rico_identity, reward, cert)

    def estimate(size, seed):
        options = api.SMCOptions(size, seed)
        batch = api.run_trajectory_smc(_RicoPaired(), make_rng(seed), options, model)
        return log(mean(map(exp, batch.log_weights)))

    opts = api.SMCOptions(64, 0)
    runs = [api.run_trajectory_smc(_RicoPaired(), make_rng(0), opts, model) for _ in range(2)]
    assert runs[0] == runs[1]
    errors = [mean((estimate(n, s) - log(z)) ** 2 for s in range(8)) for n in (64, 256, 1024)]
    assert errors[0] > errors[1] > errors[2] > 0
    assert errors[2] < 0.001


def test_rico_invalid_schedule_logits_and_support():
    api = _rico_api("TrajectoryProblem")
    model = _rico_problem(api)
    options = api.SMCOptions(1, 21)
    for groups in ((("x",), ("y",)), (("x",), ("x",), ("z",)), ((), ("x", "y"), ("z",))):
        with pytest.raises(ValueError):
            bad = replace(model, groups=groups)
            api.run_trajectory_smc(_RicoTokens(), make_rng(21), options, bad)
    for logits in ((0,), (0, -inf), (-inf, -inf), (nan, 0), (0, inf), (0, -1000)):

        def broken(name, prefix, scores, invalid=logits):
            assert name not in prefix and scores
            return invalid

        with pytest.raises(ValueError):
            api.run_trajectory_smc(
                _RicoTokens(2), make_rng(21), options, replace(model, proposal=broken)
            )
    with pytest.raises(ValueError):
        api.run_trajectory_smc(_RicoTokens(0), make_rng(21), options, model)
    with pytest.raises(ValueError):
        api.run_trajectory_smc(_RicoTokens(), make_rng(21), api.SMCOptions(0, 21), model)
    with pytest.raises(ValueError):
        api.run_trajectory_smc(_RicoTokens(), make_rng(21), replace(options, alpha=1.1), model)


def _rico_run(api, problem, options):
    return api.search_trajectories(_RicoTokens(), make_rng(options.seed), options, problem)


def test_rico_nested_mass_partition():
    api = _rico_api("certify")

    @settings(max_examples=80, derandomize=True, database=None)
    @given(strategies.lists(strategies.integers(0, 10**6), max_size=32))
    def check(weights):
        regions = (api.Region.INNER, api.Region.EXACT, api.Region.MASK, api.Region.MAX)
        terms = [api.MassTerm(regions[i % 4], log(w) if w else -inf) for i, w in enumerate(weights)]
        cert = api.certify(reversed(terms))
        expected = [sum(w for j, w in enumerate(weights) if j % 4 <= i) for i in range(4)]
        values = (cert.z_minus, cert.z_exact, cert.z_plus_mask, cert.z_plus_max)
        assert values == pytest.approx(expected, rel=1e-12)
        assert 0 <= cert.z_minus <= cert.z_exact <= cert.z_plus_mask <= cert.z_plus_max
        if expected[1]:
            task = replace(_rico_problem(api), certificates=cert)
            result = _rico_run(api, task, api.SMCOptions(1, 0))
            assert result.status is not api.Decision.INFEASIBLE

    check()


def test_rico_gap_underflow_and_validated_inner():
    api = _rico_api("Decision")
    model = _rico_problem(api)
    options = api.SMCOptions(4, 91)
    gap = _rico_run(api, model, options)
    assert gap.status is api.Decision.CERTIFICATE_INCONCLUSIVE and not gap.core
    assert gap.certificates == model.certificates
    assert (gap.batch.z_plus_mask, gap.batch.z_plus_max) == pytest.approx((0.42, 1.15))
    tiny = api.certify([api.MassTerm(api.Region.MASK, -1000.0)])
    uncertain = _rico_run(api, replace(model, certificates=tiny), options)
    assert uncertain.status is api.Decision.CERTIFICATE_INCONCLUSIVE
    assert uncertain.batch.z_plus_max >= uncertain.batch.z_plus_mask > 0
    inner = api.certify([api.MassTerm(api.Region.INNER, 0.0)])
    good = _rico_run(api, replace(model, certificates=inner), options)
    assert good.status is api.Decision.COMPLETED
    assert good.batch.z_minus == good.certificates.z_exact == 1
    with pytest.raises(ValueError):
        api.certify([api.MassTerm(api.Region.EXACT, nan)])
    with pytest.raises(ValueError):
        api.certify([api.MassTerm(api.Region.MAX, 1000)])
    with pytest.raises(ValueError):
        api.Certificates(z_minus=1, z_exact=2, z_plus_mask=0, z_plus_max=3)


def _rico_compatible(ids):
    return not {"a", "c", "g"}.issubset(ids) and not {"b", "h"}.issubset(ids)


@pytest.mark.parametrize("outer", [0, 5])
def test_rico_zero_requires_minimal_conflict(outer):
    api = _rico_api("find_quickxplain_core")
    ids = tuple("abcdefgh")
    core = tuple(api.find_quickxplain_core(ids, _rico_compatible))
    assert core == tuple(api.find_quickxplain_core(ids, _rico_compatible))
    assert not _rico_compatible(core)
    for i in range(len(core)):
        assert _rico_compatible(core[:i] + core[i + 1 :])
    assert not api.find_quickxplain_core(ids[:4], _rico_compatible)
    cert = api.certify([api.MassTerm(api.Region.MAX, log(outer))] if outer else [])
    problem = replace(_rico_problem(api), certificates=cert)
    options = api.SMCOptions(1, 10)
    with pytest.raises(ValueError):
        _rico_run(api, problem, options)
    with pytest.raises(ValueError):
        _rico_run(api, replace(problem, conflict=api.Conflict(ids[:4], _rico_compatible)), options)
    conflict = api.Conflict(ids, _rico_compatible)
    result = _rico_run(api, replace(problem, conflict=conflict), options)
    assert result.status is api.Decision.INFEASIBLE and result.core == core
    assert result.certificates.z_plus_max == pytest.approx(outer)
    assert result.certificates.z_plus_mask == 0


def test_rico_budget_before_work_and_mid_search():
    api = _rico_api("Budget")
    model = _rico_problem(api)
    for count, steps, calls in ((31, 3, 0), (32, 1, 32), (32, 0, 0)):
        provider = _RicoTokens()
        budget = api.Budget(count, steps, lambda: False)
        options = api.SMCOptions(32, 2, budget=budget)
        outcome = api.search_trajectories(provider, make_rng(2), options, model)
        assert outcome.status is api.Decision.BUDGET_EXHAUSTED
        assert len(provider.calls) == calls and outcome.batch is None
        assert not outcome.core
    clocked = _RicoTokens()
    timed = api.Budget(32, 3, lambda: len(clocked.calls) >= 7)
    with pytest.raises(api.NoBatch) as error:
        api.run_trajectory_smc(clocked, make_rng(2), api.SMCOptions(32, 2, budget=timed), model)
    assert error.value.outcome.status is api.Decision.BUDGET_EXHAUSTED
    assert len(clocked.calls) == 7


@pytest.mark.parametrize("expire", [True, False])
def test_rico_degenerate_ensemble_never_proves_zero(expire):
    api = _rico_api("SearchOutcome")
    provider = _RicoTokens()

    def eliminated(step, path):
        assert len(path) == step
        return -inf if step == 3 else 0.0

    budget = api.Budget(32, 3, lambda: expire and len(provider.calls) >= 96)
    options = api.SMCOptions(32, 29, budget=budget)
    task = _rico_problem(api, eliminated)
    result = api.search_trajectories(provider, make_rng(29), options, task)
    status = api.Decision.BUDGET_EXHAUSTED if expire else api.Decision.CERTIFICATE_INCONCLUSIVE
    assert result.status is status and not result.core
    assert result.batch.log_weights == (-inf,) * 32 and result.batch.ess == 0
    assert result.steps[-1].log_mean == -inf and not result.steps[-1].ancestors


def test_rico_early_extinction_stops_rescoring():
    api = _rico_api("NoBatch")

    def impossible(step, path):
        assert step == len(path) == 1
        return -inf

    extinct = _rico_problem(api, impossible)
    outcome = _rico_run(api, extinct, api.SMCOptions(8, 3))
    assert outcome.status is api.Decision.CERTIFICATE_INCONCLUSIVE
    assert outcome.batch is None and len(outcome.steps) == 1
    assert outcome.steps[0].ess == 0


def test_rico_nonuniform_resampling_keeps_ancestor_twist():
    api = _rico_api("search_trajectories")

    def potential(step, path):
        return (-inf, 0.0, log(3), -inf)[path["x"]] if step == 2 else 0.0

    rng = _RicoTape([0, 0.3, 0.6, 0.9] + [0.0] * 4 + [0.1] + [0.0] * 4)
    task = _rico_problem(api, potential)
    outcome = api.search_trajectories(_RicoTokens(4), rng, api.SMCOptions(4, 1), task)
    assert outcome.steps[1].ess == pytest.approx(1.6)
    assert outcome.steps[1].ancestors == (1, 2, 2, 2)
    assert outcome.batch.log_weights == pytest.approx([0, -log(3), -log(3), -log(3)])


def test_rico_rejects_invalid_numerical_inputs():
    api = _rico_api("MassTerm")

    def invalid(step, path):
        assert len(path) == step
        return nan

    with pytest.raises(ValueError):
        _rico_run(api, _rico_problem(api, invalid), api.SMCOptions(1, 1))
    with pytest.raises(ValueError):
        api.certify([api.MassTerm(None, 0)])
    with pytest.raises(ValueError):
        api.find_quickxplain_core(("a", "c"), bool)
    with pytest.raises(ValueError):
        api.Budget(-1, 3, lambda: False)
