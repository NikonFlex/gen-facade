"""HTTP-контракт студии и сохранение пользовательских данных между сессиями."""

import pytest
from fastapi.testclient import TestClient

from lume.contracts import (
    GenerationResult,
    RefusalCode,
    SearchStatus,
    SiteProvenance,
    UncertaintyKind,
)
from lume.contracts.migration_registry import load_interface_registry
from lume.contracts.openapi import build_studio_openapi
from lume.contracts.style_registry import (
    CellEvidenceCode,
    RecipeOrigin,
    ResolvedRecipeEntry,
    load_style_registry,
)
from lume.inference import Decision


def _studio_api():
    from lume import studio

    if not hasattr(studio, "create_app"):
        pytest.fail("lume.studio.create_app отсутствует")
    return studio


def _studio_result(status):
    completed = status is SearchStatus.COMPLETED
    impossible = status is SearchStatus.INFEASIBLE_ON_LATTICE
    return GenerationResult(
        search_status=status,
        site_provenance=SiteProvenance.GEOJSON_EXPLICIT,
        insolation_certified=False,
        z_minus=0.1 if completed else 0.0,
        z_plus_max=0.0 if impossible else 0.8,
        portfolio_sheet_ids=("sheet",),
        uncertainty_kinds=frozenset({UncertaintyKind.NEIGHBOR_HEIGHT}),
        lattice_hash="a" * 64,
        quickxplain_core=("pier<3", "sun") if impossible else (),
    )


def _studio_page(client, path="/studio"):
    response = client.request("GET", path)
    assert response.status_code == 200 and "text/html" in response.headers["content-type"]
    return response.text


def _studio_client(api, tmp_path, **context):
    return TestClient(api.create_app(tmp_path / "state.sqlite", api.Workspace(**context)))


def test_studio_routes_and_schema(tmp_path):
    api = _studio_api()
    client = TestClient(api.create_app(tmp_path / "studio.db"))
    assert client.request("GET", "/openapi.json").json() == build_studio_openapi()
    routes = load_interface_registry().studio_routes
    assert len(routes) == 8
    for route in routes:
        assert route.summary in _studio_page(client, route.path)
    assert client.request("GET", "/wrong").status_code == 404
    assert client.post("/catalog").status_code == 405
    with pytest.raises(NotImplementedError):
        api.studio_openapi_stub()


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (SearchStatus.COMPLETED, None),
        (SearchStatus.CERTIFICATE_INCONCLUSIVE, RefusalCode.CERTIFICATE_INCONCLUSIVE),
        (SearchStatus.INFEASIBLE_ON_LATTICE, RefusalCode.INFEASIBLE),
        (SearchStatus.NEEDS_INPUT, RefusalCode.NEEDS_INPUT),
    ],
)
def test_studio_terminal_card(tmp_path, status, code):
    api = _studio_api()
    result = _studio_result(status)
    mask = 0.0 if result.z_plus_max == 0 else 0.3
    card = api.RunCard(result=result, z_plus_mask=mask)
    body = _studio_page(_studio_client(api, tmp_path, runs=(card,)))
    assert status.name in body
    for label, value in [("Z-", result.z_minus), ("Z+_mask", mask), ("Z+_max", result.z_plus_max)]:
        assert f"{label} = {value}" in body
    if code is None:
        assert "sheet" in body
    else:
        assert code.value in body and "COMPLETED" not in body
    if status is SearchStatus.INFEASIBLE_ON_LATTICE:
        assert all(t in body for t in ("QuickXPlain", "pier&lt;3", "sun", "a" * 64))
    if status is SearchStatus.NEEDS_INPUT:
        assert "neighbor_height" in body


def test_studio_budget_and_cancellation(tmp_path):
    api = _studio_api()
    result = _studio_result(SearchStatus.CANCELLED)
    cancelled = api.RunCard(result=result, z_plus_mask=0.3)
    plain = _studio_page(_studio_client(api, tmp_path, runs=(cancelled,)))
    assert "CANCELLED" in plain and "BUDGET_EXHAUSTED" not in plain
    budget = api.RunCard(
        result=result,
        z_plus_mask=0.3,
        decision=Decision.BUDGET_EXHAUSTED,
        detail="лимит времени <b>",
    )
    body = _studio_page(_studio_client(api, tmp_path, runs=(budget,)))
    assert "BUDGET_EXHAUSTED" in body and "лимит времени &lt;b&gt;" in body
    assert "CANCELLED" in body and RefusalCode.BUDGET_EXCEEDED.value in body
    assert "COMPLETED" not in body and "лимит времени <b>" not in body


def test_studio_waits_and_refusals(tmp_path):
    api = _studio_api()
    for state in (SearchStatus.QUEUED, SearchStatus.RUNNING):
        body = _studio_page(_studio_client(api, tmp_path, runs=(api.Waiting(status=state),)))
        assert state.name in body and "COMPLETED" not in body
        assert ("PENDING" in body) == (state is SearchStatus.QUEUED)
    for code in RefusalCode:
        text = _studio_page(_studio_client(api, tmp_path, runs=(code,)))
        assert code.value in text and "COMPLETED" not in text
    with pytest.raises(ValueError):
        api.Waiting(status=SearchStatus.COMPLETED)


def _studio_entries():
    return tuple(
        ResolvedRecipeEntry(item_id=i, enabled=True, origin=origin, evidence=cell)
        for i, (origin, cell) in enumerate(
            [
                (RecipeOrigin.ATTESTED_SOURCE, CellEvidenceCode.ATTESTED_E),
                (RecipeOrigin.ATTESTED_SOURCE, CellEvidenceCode.ATTESTED_V),
                (RecipeOrigin.DETERMINISTIC_FALLBACK, CellEvidenceCode.HYPOTHESIS_H),
                (RecipeOrigin.DIRECT_USER_OVERRIDE, CellEvidenceCode.UNATTESTED),
            ],
            1,
        )
    )


def test_studio_query_and_evidence(tmp_path):
    api = _studio_api()
    entries = _studio_entries()
    query = api.HeightQuery(neighbor_id="n<script>", critical_height_m=7.25)
    card = api.RunCard(
        result=_studio_result(SearchStatus.NEEDS_INPUT),
        z_plus_mask=0.3,
        query=query,
        recipe=entries,
    )
    body = _studio_page(_studio_client(api, tmp_path, runs=(card,)))
    for expected in (
        "Active Height Query",
        "n&lt;script&gt;",
        "7.25",
        "ATTESTED_E",
        "ATTESTED_V",
        "DETERMINISTIC_FALLBACK",
        "USER_OVERRIDE",
    ):
        assert expected in body
    assert "<script>" not in body and "COMPLETED" not in body
    with pytest.raises(ValueError):
        api.RunCard(result=card.result, z_plus_mask=0.3, recipe=entries * 2)
    wrong = entries[2].model_copy(update={"origin": RecipeOrigin.ATTESTED_SOURCE})
    with pytest.raises(ValueError):
        api.RunCard(result=card.result, z_plus_mask=0.3, recipe=(wrong,))


def test_studio_rejects_contradictory_evidence():
    api = _studio_api()
    result = _studio_result(SearchStatus.COMPLETED)
    for mask in (-1, 0, 0.81, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            api.RunCard(result=result, z_plus_mask=mask)
    for decision in (Decision.BUDGET_EXHAUSTED, Decision.INFEASIBLE):
        with pytest.raises(ValueError):
            api.RunCard(result=result, z_plus_mask=0.3, decision=decision)
    with pytest.raises(ValueError):
        api.RunCard(
            result=result,
            z_plus_mask=0.3,
            query=api.HeightQuery(neighbor_id="abc", critical_height_m=2),
        )
    with pytest.raises(ValueError):
        api.RunCard(result=_studio_result(SearchStatus.CERTIFICATE_INCONCLUSIVE), z_plus_mask=0)
    with pytest.raises(ValueError):
        api.RunCard(
            result=_studio_result(SearchStatus.INFEASIBLE_ON_LATTICE).model_copy(
                update={"z_plus_max": 0.8}
            ),
            z_plus_mask=0.5,
        )


def test_studio_atomic_edits_and_markup_restart(tmp_path):
    api = _studio_api()
    client = _studio_client(api, tmp_path)
    for path, fields, stale in [
        ("/studio", {"house": "дом <one>"}, {"house": "overwrite"}),
        ("/markup", {"queue": ["Z9", "A1"]}, {"queue": ["overwrite"]}),
    ]:
        first = client.post(path, json={"version": 0, **fields})
        assert first.status_code == 200 and first.json()["version"] == 1
        other = _studio_client(api, tmp_path)
        assert other.post(path, json={"version": 0, **stale}).status_code == 409
        assert "overwrite" not in _studio_page(client, path)
    assert client.post("/markup", json={"version": 1, "queue": ["a", "a"]}).status_code == 422
    reopened = _studio_client(api, tmp_path)
    queue = _studio_page(reopened, "/markup")
    assert queue.index("Z9") < queue.index("A1")
    assert "дом &lt;one&gt;" in _studio_page(reopened)
    assert client.post("/markup", json={"version": 1, "queue": []}).status_code == 200
    assert "Z9" not in _studio_page(reopened, "/markup")


def test_studio_blind_review_and_ties(tmp_path):
    api = _studio_api()
    pair = api.Comparison(
        input_id="plan42",
        left=api.Variant(model="baseline", output="red"),
        right=api.Variant(model="network", output="blue"),
    )
    client = _studio_client(api, tmp_path, comparison=pair)
    lab = _studio_page(client, "/lab")
    assert all(t in lab for t in ("plan42", "baseline", "network", "red", "blue"))
    for path in ("/review", "/study"):
        body = _studio_page(client, path)
        assert "red" in body and "blue" in body
        assert "network" not in body and "baseline" not in body
    for choice in ("tie", "left", "right"):
        assert client.post("/study", json={"choice": choice}).status_code == 200
    assert client.post("/study", json={"choice": "unknown"}).status_code == 422
    assert "tie = 1" in _studio_page(_studio_client(api, tmp_path, comparison=pair), "/study")
    second = pair.model_copy(update={"input_id": "other"})
    fresh = _studio_client(api, tmp_path, comparison=second)
    assert "tie = 0" in _studio_page(fresh, "/study")
    empty = _studio_client(api, tmp_path)
    assert empty.post("/study", json={"choice": "tie"}).status_code == 409


def test_studio_read_views(tmp_path):
    api = _studio_api()
    client = _studio_client(api, tmp_path, manifest=("train 12/24",), rules=("G3 <height> СП 42",))
    assert "train 12/24" in _studio_page(client, "/data")
    assert "G3 &lt;height&gt; СП 42" in _studio_page(client, "/rules")
    catalog = _studio_page(client, "/catalog")
    registry = load_style_registry()
    assert catalog.count("<td>") == 24 * 183
    assert all(profile.label in catalog for profile in registry.profiles)
    for item in registry.items:
        cells = "".join(
            f"<td>{item.evidence_by_profile[str(p.profile_id)]}</td>" for p in registry.profiles
        )
        assert cells in catalog
