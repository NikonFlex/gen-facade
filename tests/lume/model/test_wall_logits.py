"""gf#898. Оба декодера работают с тем же префиксом, что и траекторный SMC."""

import hashlib
import math
import struct
from dataclasses import dataclass, replace
from importlib import import_module
from importlib.util import find_spec

import pytest

from lume import inference
from lume.contracts import (
    CandidateLattice,
    CandidateSlot,
    ConstraintGraph,
    LogitProvider,
    OpeningCandidate,
    OpeningShape,
    RhythmMode,
    SlotFactor,
    WallRhythm,
    make_rng,
)
from lume.geometry import LatticeBuild, Placement


def _wall_api():
    from lume import model

    if not hasattr(model, "build_model"):
        pytest.fail("gf#898: отсутствует build_model для трёх тактов")
    return model


def _wall_torch():
    # Только отсутствие train допускает пропуск. Сломанная установка должна упасть.
    if find_spec("torch") is None:
        return pytest.importorskip("torch")
    return import_module("torch")


def _wall_net(api, causal=False, seed=42):
    kind = api.Architecture.AR if causal else api.Architecture.MASKGIT
    return api.build_model(api.ModelConfig.compact(kind), make_rng(seed))


def _opening_pool(count):
    return tuple(
        OpeningCandidate(
            candidate_id=f"shape-{i}",
            shape=tuple(OpeningShape)[i % len(OpeningShape)],
            width_m=0.81713 + 0.05 * i,
            height_m=1.231 + i * 0.001,
            is_mandatory=i < 5,
        )
        for i in range(count)
    )


@dataclass(frozen=True)
class _WallInputs:
    graph: ConstraintGraph
    lattice: CandidateLattice
    domains: dict[str, int]
    fixed: tuple[Placement, ...]

    def condition(self, api):
        return api.build_condition(self.graph, self.lattice, self.domains, self.fixed)


def _wall_inputs():
    walls = tuple(
        WallRhythm(wall_id=name, rhythm_mode=mode, axes_m=(0.5, 2.0))
        for name, mode in zip(("west", "east"), (RhythmMode.MIRROR, RhythmMode.FREE), strict=True)
    )
    slots = tuple(CandidateSlot(slot_id=f"s{i}", candidates=_opening_pool(9)) for i in range(5))
    lattice = CandidateLattice(
        slots=(*slots, CandidateSlot(slot_id="bay", candidates=_opening_pool(41))),
        lattice_hash="geometry",
    )
    links = tuple(
        Placement(slot_id=s.slot_id, candidate_id=f"shape-{i}") for i, s in enumerate(slots)
    )
    build = LatticeBuild(lattice=lattice, fixed_openings=links, rhythms=walls, slot_frames=())
    domains = {"bay": 41, **{s.slot_id: 1 for s in slots}}
    graph = ConstraintGraph(
        graph_id="two-walls",
        wing_horizons_tact1=("wing",),
        wall_rhythms_tact2=build.rhythms,
        slot_factors_tact3=tuple(SlotFactor(slot_id=k, domain_size=v) for k, v in domains.items()),
        active_room_count=2,
        max_separator_width=1,
    )
    return _WallInputs(
        graph, build.lattice, dict(domains, east=3, west=3, wing=2), build.fixed_openings
    )


def _wall_scores_bytes(scores):
    return b"".join(struct.pack(f"<{len(row)}d", *row) for row in scores.values())


@pytest.mark.parametrize("causal", [True, False])
def test_wall_score_all_positions_seed_and_prefix(causal):
    api = _wall_api()
    torch = _wall_torch()

    original = torch.get_rng_state().clone()
    inputs = _wall_inputs()
    condition = inputs.condition(api)
    provider = _wall_net(api, causal).bind(condition)
    assert isinstance(provider, LogitProvider)
    assert condition.groups == (("wing",), ("west", "east"), ("bay", "s0", "s1", "s2", "s3", "s4"))
    assert provider.variable_ids == sum(condition.groups, ())
    for path in ({}, {"wing": 1}, {"wing": 1, "west": 0, "east": 2}):
        scores = provider.score_step(path)
        assert tuple(scores) == provider.variable_ids
        assert {k: len(v) for k, v in scores.items()} == inputs.domains
        assert all(isinstance(v, tuple) and all(map(math.isfinite, v)) for v in scores.values())
        first = _wall_scores_bytes(scores)
        assert first == _wall_scores_bytes(provider.score_step(path))
        again = _wall_net(api, causal).bind(condition)
        assert first == _wall_scores_bytes(again.score_step(dict(reversed(path.items()))))
        assert scores != _wall_net(api, causal, 43).bind(condition).score_step(path)
    assert provider.score_step({"wing": 0})["west"] != provider.score_step({"wing": 1})["west"]
    assert torch.equal(torch.get_rng_state(), original)


def test_wall_attention_bidirectional_and_tact_causal():
    api = _wall_api()
    _wall_torch()
    cond = _wall_inputs().condition(api)
    ar = _wall_net(api, True).bind(cond)
    mask = _wall_net(api).bind(cond)
    before = {"wing": 0, "west": 1}
    after = dict(before, west=2, bay=40)
    for name in ("wing", "west", "east"):
        assert ar.score_step(before)[name] == ar.score_step(after)[name]
        assert mask.score_step(before)[name] != mask.score_step(after)[name]
    assert ar.score_step(before)["bay"] != ar.score_step(after)["bay"]
    assert ar.score_step(before) == ar.score_step(dict(before, bay=40))
    assert mask.score_step({})["east"] != mask.score_step({"west": 0})["east"]


@pytest.mark.parametrize("causal", [True, False])
def test_wall_candidate_order_geometry_and_fixed_links(causal):
    api = _wall_api()
    _wall_torch()
    net = _wall_net(api, causal)
    data = _wall_inputs()
    slots = data.lattice.slots
    pool = slots[-1].candidates
    original = data.lattice.model_dump_json()
    cond = data.condition(api)
    scores = net.bind(cond).score_step({})
    assert len(set(scores["bay"])) == len(pool)
    flipped = slots[-1].model_copy(update={"candidates": pool[::-1]})
    lattice = data.lattice.model_copy(update={"slots": (*slots[:-1], flipped)})
    other = replace(data, lattice=lattice).condition(api)
    assert net.bind(other).score_step({})["bay"] == pytest.approx(scores["bay"][::-1], abs=1e-5)
    moved = pool[0].model_copy(update={"width_m": pool[0].width_m + 0.012})
    changed = slots[-1].model_copy(update={"candidates": (moved, *pool[1:])})
    lattice = data.lattice.model_copy(update={"slots": (*slots[:-1], changed)})
    updated = net.bind(replace(data, lattice=lattice).condition(api)).score_step({})
    assert updated["bay"][0] != scores["bay"][0]
    assert data.lattice.model_dump_json() == original


def test_wall_exact_fixed_domains():
    api = _wall_api()
    data = _wall_inputs()
    cond = data.condition(api)
    slots = data.lattice.slots
    for i, link in enumerate(data.fixed):
        assert cond.candidates[link.slot_id] == (slots[i].candidates[i],)
    assert cond.candidates["bay"] == slots[-1].candidates
    assert len({cond.candidates[p.slot_id][0].width_m for p in data.fixed}) == 5


def test_wall_condition_depends_on_axes_and_fixed_choice():
    api = _wall_api()
    _wall_torch()
    inputs = _wall_inputs()
    net = _wall_net(api)
    left, right = inputs.graph.wall_rhythms_tact2
    new_left = left.model_copy(update={"axes_m": (1.1, 2.7)})
    graph = inputs.graph.model_copy(update={"wall_rhythms_tact2": (new_left, right)})
    links = (*inputs.fixed[:-1], Placement(slot_id="s4", candidate_id="shape-1"))
    before = net.bind(inputs.condition(api)).score_step({})
    for variant in (replace(inputs, graph=graph), replace(inputs, fixed=links)):
        assert net.bind(variant.condition(api)).score_step({})["east"] != before["east"]


@pytest.mark.parametrize("causal", [True, False])
def test_wall_smc_three_steps(causal):
    api = _wall_api()
    _wall_torch()
    cond = _wall_inputs().condition(api)
    provider = _wall_net(api, causal).bind(cond)
    problem = inference.TrajectoryProblem(
        groups=cond.groups,
        proposal=lambda name, path, row: row if name not in path else (),
        log_potential=lambda step, path: 0.0 if len(path) >= step else -math.inf,
        certificates=inference.Certificates(z_minus=1, z_exact=1, z_plus_mask=1, z_plus_max=1),
    )
    result = inference.search_trajectories(
        provider, make_rng(42), inference.SMCOptions(particles=4, seed=42), problem
    )
    assert result.status is inference.Decision.COMPLETED
    assert len(result.steps) == 3 and result.batch is not None
    assert len(result.batch.trajectories) == 4
    for path in result.batch.trajectories:
        assert tuple(path) == provider.variable_ids
        assert 0 <= path["bay"] < 41 and all(path[f"s{i}"] == 0 for i in range(5))


def test_wall_production_parameter_count_and_configuration():
    api = _wall_api()
    torch = _wall_torch()

    original = torch.get_rng_state().clone()
    net = api.build_model(api.ModelConfig.production(api.Architecture.MASKGIT), make_rng(42))
    count = sum(p.numel() for p in net.parameters() if p.requires_grad)
    assert 5_000_000 <= count <= 10_000_000
    assert all(p.device == torch.device("cpu") for p in net.parameters())
    assert len(net.bind(_wall_inputs().condition(api)).score_step({})["bay"]) == 41
    assert torch.equal(torch.get_rng_state(), original)


def test_wall_invalid_profile():
    api = _wall_api()
    with pytest.raises(ValueError):
        api.ModelConfig(architecture=api.Architecture.AR, width=17, heads=3, depth=1)
    with pytest.raises(ValueError):
        api.ModelConfig(architecture=api.Architecture.AR, width=16, heads=0, depth=0)


@pytest.mark.parametrize("causal", [True, False])
def test_wall_training_backpropagates_through_attention(causal):
    api = _wall_api()
    torch = _wall_torch()

    net = _wall_net(api, causal)
    assert isinstance(net, torch.nn.Module)
    assert sum(p.numel() for p in net.parameters()) < 500_000
    cond = _wall_inputs().condition(api)
    rows = net(cond, {"wing": 1, "west": 2})
    loss = -rows["bay"].log_softmax(dim=0)[-1]
    loss.backward()
    gradients = [p.grad for p in net.parameters() if p.requires_grad]
    assert all(g is not None and torch.isfinite(g).all() for g in gradients)
    assert any(g.abs().sum() > 0 for g in gradients)
    prior = net.bind(cond).score_step({})
    with torch.no_grad():
        for p in net.parameters():
            p.zero_()
    assert net.bind(cond).score_step({}) != prior


def test_wall_explicit_analytic_prior_and_stub():
    api = _wall_api()
    data = _wall_inputs()
    prior = api.AnalyticPrior(data.condition(api))
    assert isinstance(prior, LogitProvider)
    scores = prior.score_step({"wing": 1})
    assert scores == prior.score_step({})
    assert tuple(scores) == prior.variable_ids
    assert scores["bay"][0] > scores["bay"][-1]
    assert {name: len(row) for name, row in scores.items()} == data.domains
    with pytest.raises(NotImplementedError):
        api.build_logit_provider_stub(data.graph)


@pytest.mark.parametrize(
    "path", [{"other": 1}, {"wing": -1}, {"bay": 41}, {"s0": 1}, {"west": True}, {"east": 0.5}]
)
@pytest.mark.parametrize("neural", [True, False])
def test_wall_invalid_assignments(path, neural):
    api = _wall_api()
    if neural:
        _wall_torch()
    cond = _wall_inputs().condition(api)
    provider = _wall_net(api).bind(cond) if neural else api.AnalyticPrior(cond)
    with pytest.raises(ValueError):
        provider.score_step(path)


def test_wall_reject_inconsistent_graph_and_domains():
    api = _wall_api()
    data = _wall_inputs()
    graph = data.graph
    domains = data.domains
    for change in ({"wing": 0}, {"east": True}, {"west": 1.5}, {"bay": 2}, {"extra": 1}):
        with pytest.raises(ValueError):
            replace(data, domains=domains | change).condition(api)
    with pytest.raises(ValueError):
        replace(data, domains={"wing": 2}).condition(api)
    for names in ((), ("east",), ("wing", "wing")):
        bad = graph.model_copy(update={"wing_horizons_tact1": names})
        with pytest.raises(ValueError):
            replace(data, graph=bad).condition(api)
    changed = SlotFactor(slot_id="bay", domain_size=40)
    factors = (changed, *graph.slot_factors_tact3[1:])
    other = graph.model_copy(update={"slot_factors_tact3": factors})
    with pytest.raises(ValueError):
        replace(data, graph=other, domains=dict(domains, bay=40)).condition(api)


def test_wall_reject_broken_links_and_lattice():
    api = _wall_api()
    data = _wall_inputs()
    bad = Placement(slot_id="s1", candidate_id="lost")
    extra = Placement(slot_id="missing", candidate_id="shape-1")
    free = Placement(slot_id="bay", candidate_id="shape-3")
    for links in (
        (),
        (*data.fixed, data.fixed[0]),
        (*data.fixed, extra),
        (*data.fixed, free),
        (data.fixed[0], bad, *data.fixed[2:]),
    ):
        with pytest.raises(ValueError):
            replace(data, fixed=links).condition(api)
    pool = data.lattice.slots[-1]
    first = pool.candidates[0]
    huge = first.model_copy(update={"height_m": math.inf})
    slots = data.lattice.slots
    for items in ((), (first, *pool.candidates), (huge, *pool.candidates[1:])):
        updated = pool.model_copy(update={"candidates": items})
        with pytest.raises(ValueError):
            _wall_lattice_variant(data, (*slots[:-1], updated)).condition(api)
    for subset in (slots[:-1], (*slots, pool)):
        with pytest.raises(ValueError):
            _wall_lattice_variant(data, subset).condition(api)


def _wall_lattice_variant(data, slots):
    return replace(data, lattice=data.lattice.model_copy(update={"slots": slots}))


def _wall_refusal(api, path, reason):
    with pytest.raises(api.CheckpointError) as caught:
        api.load_checkpoint(path)
    assert caught.value.reason is reason
    assert str(caught.value)


@pytest.mark.parametrize("causal", [True, False])
def test_wall_checkpoint_deterministic_after_weight_change(tmp_path, causal):
    api = _wall_api()
    torch = _wall_torch()

    original = torch.get_rng_state().clone()
    net = _wall_net(api, causal)
    with torch.no_grad():
        next(net.parameters()).mul_(0.25)
    cond = _wall_inputs().condition(api)
    path = tmp_path / "layout.bin"
    digest = api.save_checkpoint(net, path)
    assert digest == hashlib.sha256(path.read_bytes()).hexdigest()
    clone = api.load_checkpoint(path, expected_sha256=digest)
    assert clone.config == net.config
    assert all(torch.equal(a, b) for a, b in zip(net.parameters(), clone.parameters(), strict=True))
    assert clone.bind(cond).score_step({}) == net.bind(cond).score_step({})
    second = tmp_path / "again.bin"
    assert api.save_checkpoint(clone, second) == digest
    assert second.read_bytes() == path.read_bytes()
    assert torch.equal(torch.get_rng_state(), original)
    with pytest.raises(api.CheckpointError) as caught:
        api.load_checkpoint(path, expected_sha256="0" * 64)
    assert caught.value.reason is api.CheckpointReason.CHECKSUM


def test_wall_checkpoint_missing_unreadable_corrupt(tmp_path):
    api = _wall_api()
    reason = api.CheckpointReason
    path = tmp_path / "weights"
    _wall_refusal(api, path, reason.MISSING)
    _wall_refusal(api, tmp_path, reason.IO)
    path.write_bytes(b"damaged")
    _wall_refusal(api, path, reason.CHECKSUM)


def test_wall_checkpoint_payload_corruption(tmp_path):
    api = _wall_api()
    _wall_torch()
    reason = api.CheckpointReason
    path = tmp_path / "weights"
    api.save_checkpoint(_wall_net(api), path)
    saved = path.read_bytes()
    for broken in (b"", saved[:-1], saved[:-33] + bytes([saved[-33] ^ 1]) + saved[-32:]):
        path.write_bytes(broken)
        _wall_refusal(api, path, reason.CHECKSUM)


def test_wall_checkpoint_schema_length_and_nonfinite(tmp_path):
    api = _wall_api()
    _wall_torch()
    path = tmp_path / "invalid.bin"
    api.save_checkpoint(_wall_net(api), path)
    version, config, raw = path.read_bytes()[:-32].split(b"\n", 2)
    reason = api.CheckpointReason
    header = version + b"\n" + config + b"\n"
    for payload, expected in (
        (b"next\n" + config + b"\n" + raw, reason.VERSION),
        (version + b"\n{}\n" + raw, reason.FORMAT),
        (version, reason.FORMAT),
        (header + raw[:-4], reason.FORMAT),
        (header + struct.pack("<f", math.nan) + raw[4:], reason.NONFINITE),
    ):
        path.write_bytes(payload + hashlib.sha256(payload).digest())
        _wall_refusal(api, path, expected)


def test_wall_nonfinite_model_never_returns_nan(tmp_path):
    api = _wall_api()
    torch = _wall_torch()

    net = _wall_net(api)
    with torch.no_grad():
        next(net.parameters()).fill_(math.inf)
    with pytest.raises(FloatingPointError):
        net.bind(_wall_inputs().condition(api)).score_step({})
    with pytest.raises(api.CheckpointError) as caught:
        api.save_checkpoint(net, tmp_path / "bad.bin")
    assert caught.value.reason is api.CheckpointReason.NONFINITE


def test_wall_free_lattice_snapshot_and_full_assignment():
    api = _wall_api()
    _wall_torch()
    inputs = _wall_inputs()
    graph = inputs.graph.model_copy(
        update={"slot_factors_tact3": inputs.graph.slot_factors_tact3[:1]}
    )
    lattice = inputs.lattice.model_copy(update={"slots": inputs.lattice.slots[-1:]})
    domains = {"wing": 1, "west": 3, "east": 1, "bay": 41}
    cond = api.build_condition(graph, lattice, domains)
    domains.clear()
    config = api.ModelConfig(architecture=api.Architecture.AR, width=24, heads=3, depth=1)
    net = api.build_model(config, make_rng(17))
    row = net.bind(cond).score_step({"wing": 0, "west": 2, "east": 0, "bay": 40})
    assert tuple(map(len, row.values())) == (1, 3, 1, 41)
    assert all(math.isfinite(x) for scores in row.values() for x in scores)
    wall = graph.wall_rhythms_tact2[0].model_copy(update={"axes_m": (math.nan,)})
    bad = graph.model_copy(update={"wall_rhythms_tact2": (wall, graph.wall_rhythms_tact2[1])})
    with pytest.raises(ValueError):
        api.build_condition(bad, lattice, {"wing": 1, "west": 3, "east": 1, "bay": 41})
