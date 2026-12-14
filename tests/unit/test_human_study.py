"""Опыт с оценками людей (gf#389): слепой набор, 2AFC-API и математика разбора."""

import itertools
import json

import numpy
import pytest
from fastapi.testclient import TestClient

from genfacade import config
from genfacade.metrics import human_study
from genfacade.schema import Mode, Refusal
from genfacade.viewer.app import create_app

METHODS = ("reference", "model", "genplan", "random")
HOUSES = ("h1", "h2", "h3", "h4")


@pytest.fixture
def realtest(tmp_path, house):
    """Папка как у realtest: четыре строки на четырёх домах."""
    root = tmp_path / "real"
    for method in METHODS:
        folder = root / Mode.WITH_OPENINGS / method
        folder.mkdir(parents=True)
        for name in HOUSES:
            (folder / f"{name}.json").write_text(house.model_dump_json())
    return root


@pytest.fixture
def built(realtest, tmp_path, cfg):
    out = tmp_path / "study"
    settings = human_study.StudyOptions(houses=4, pairs_per_rater=10, attention_pairs=4,
                                        repeat_pairs=2, seed=5)
    human_study.build_study(realtest, out, cfg, settings)
    return out


@pytest.fixture
def client(built, tmp_path):
    (tmp_path / "viewer.toml").write_text(f'[paths]\nruns_dir = "{tmp_path / "runs"}"\n')
    return TestClient(create_app(config.load(tmp_path), study=built))


def manifest_of(study):
    return json.loads((study / human_study.MANIFEST).read_text())


def test_build_is_blind_and_balanced(built):
    found = manifest_of(built)
    names = [path.name for path in (built / human_study.SHEETS).glob("*.svg")]
    assert names and all(not any(method in name for method in METHODS) for name in names)
    base = [pair for pair in found["pairs"] if pair["kind"] == human_study.PairKind.BASE]
    controls = [pair for pair in found["pairs"]
                if pair["kind"] == human_study.PairKind.ATTENTION]
    repeats = [pair for pair in found["pairs"] if pair["kind"] == human_study.PairKind.REPEAT]
    assert len(controls) >= 3 and len(repeats) == 2
    for group in (base, controls):
        assert sum(pair["flipped"] for pair in group) == len(group) // 2
    for pair in found["pairs"]:
        left, right = found["sheets"][pair["left"]], found["sheets"][pair["right"]]
        assert left["house"] == right["house"] == pair["house"]
        assert left["method"] != right["method"]
    for control in controls:
        left = found["sheets"][control["left"]]["method"]
        assert (control["expect"] == human_study.Choice.LEFT) is (left == "reference")
    by_id = {pair["id"]: pair for pair in found["pairs"]}
    for repeat in repeats:
        source = by_id[repeat["repeat_of"]]
        assert (repeat["left"], repeat["right"]) == (source["right"], source["left"])


def test_build_accepts_named_folders(realtest, tmp_path, cfg):
    folders = {method: realtest / Mode.WITH_OPENINGS / method for method in METHODS}
    out = tmp_path / "dict-study"
    settings = human_study.StudyOptions(houses=1, pairs_per_rater=4, attention_pairs=1,
                                        repeat_pairs=1, seed=2)
    human_study.build_study(folders, out, cfg, settings)
    assert (out / human_study.MANIFEST).is_file()
    assert len(list((out / human_study.SHEETS).glob("*.svg"))) == len(METHODS)


def test_api_never_leaks_method_names(client, built):
    assert client.get("/study").status_code == 200
    got = client.get("/api/study/next", params={"rater": "ann"}).json()
    assert set(got) == {"pair_id", "index", "total", "left_url", "right_url"}
    assert got["total"] == len(manifest_of(built)["pairs"])
    body = json.dumps(got)
    assert not [method for method in METHODS if method in body]
    for url in (got["left_url"], got["right_url"]):
        assert url.startswith("/api/study/sheet/") and url.endswith(".svg")
        sheet = client.get(url)
        assert sheet.status_code == 200 and sheet.text.startswith("<svg")


@pytest.mark.parametrize("name", ["manifest.json", "nope.svg", "..", "../../manifest.json"])
def test_sheet_path_is_guarded(client, name):
    got = client.get(f"/api/study/sheet/{name}")
    assert got.status_code == 404
    assert "p001" not in got.text and '"pairs"' not in got.text


def test_missing_sheet_is_refused_with_code(client):
    got = client.get("/api/study/sheet/nope.svg")
    assert got.json()["detail"]["code"] == Refusal.NO_STUDY_ITEM


def test_vote_is_idempotent(client, built):
    first = client.get("/api/study/next", params={"rater": "ann"}).json()
    body = {"rater": "ann", "pair_id": first["pair_id"], "choice": "left",
            "left_good": True, "right_good": None}
    saved = client.post("/api/study/vote", json=body)
    assert saved.status_code == 200 and saved.json()["duplicate"] is False
    again = client.post("/api/study/vote", json=body)
    assert again.status_code == 200 and again.json()["duplicate"] is True
    lines = (built / "votes" / "ann.jsonl").read_text().splitlines()
    assert len(lines) == 1
    second = client.get("/api/study/next", params={"rater": "ann"}).json()
    assert second["pair_id"] != first["pair_id"]


def test_walk_answers_every_pair_and_finishes(client):
    seen = set()
    while True:
        got = client.get("/api/study/next", params={"rater": "bob"}).json()
        if got.get("done"):
            assert len(seen) == got["total"]
            break
        seen.add(got["pair_id"])
        body = {"rater": "bob", "pair_id": got["pair_id"], "choice": "tie"}
        saved = client.post("/api/study/vote", json=body).json()
        assert saved["done"] == (len(seen) == got["total"])


@pytest.mark.slow
def test_bad_rater_and_unknown_study_are_refused(client, tmp_path):
    got = client.get("/api/study/next", params={"rater": "../evil"})
    assert got.status_code == 422 and got.json()["detail"]["code"] == Refusal.INVALID_REQUEST
    empty = TestClient(create_app(config.load(tmp_path), study=tmp_path / "absent"))
    gone = empty.get("/api/study/next", params={"rater": "ann"})
    assert gone.status_code == 404 and gone.json()["detail"]["code"] == Refusal.NO_STUDY


def write_study(tmp_path, specs, votes, metrics=None):
    """Рукописный опыт: пары (дом, левая строка, правая строка, вид) и голоса."""
    study = tmp_path / "manual"
    (study / human_study.VOTES).mkdir(parents=True)
    sheets, pairs = {}, []
    for number, spec in enumerate(specs, 1):
        pair = {"id": f"p{number:03d}", "house": spec["house"], "kind": spec["kind"]}
        for side in ("left", "right"):
            name = f"s{number}{side[0]}.svg"
            sheets[name] = {"house": spec["house"], "method": spec[side]}
            pair[side] = name
        if "expect" in spec:
            pair["expect"] = spec["expect"]
        pairs.append(pair)
    for number, spec in enumerate(specs, 1):
        if "repeat_of" in spec:
            pairs[number - 1]["repeat_of"] = f"p{spec['repeat_of']:03d}"
    manifest = {"mode": Mode.WITH_OPENINGS, "seed": 1, "houses": ["h1"], "methods": METHODS,
                "sheets": sheets, "pairs": pairs}
    (study / human_study.MANIFEST).write_text(json.dumps(manifest))
    with (study / human_study.VOTES / "rater.jsonl").open("w") as out:
        for rater, pair_id, choice, left_good, right_good in votes:
            record = {"rater": rater, "pair_id": pair_id, "choice": choice,
                      "left_good": left_good, "right_good": right_good}
            out.write(json.dumps(record) + "\n")
    if metrics is not None:
        rows = {f"/run/{method}": values for method, values in metrics.items()}
        (tmp_path / "metrics.json").write_text(json.dumps({"rows": rows}))
    return study


def base_specs(houses: int) -> list[dict]:
    """Все пары четырёх строк на каждом доме — одинаковая сетка для тестов разбора."""
    return [{"house": f"h{house}", "left": METHODS[i], "right": METHODS[j],
             "kind": human_study.PairKind.BASE}
            for house in range(houses) for i, j in itertools.combinations(range(4), 2)]


def ranking_votes(specs, raters=("a", "b", "c")):
    """Голоса «лучшая строка побеждает» по порядку METHODS и отметки годности."""
    order = {method: number for number, method in enumerate(METHODS)}
    votes = []
    for number, spec in enumerate(specs, 1):
        pair_id = f"p{number:03d}"
        better = spec["left"] if order[spec["left"]] < order[spec["right"]] else spec["right"]
        choice = human_study.Choice.LEFT if better == spec["left"] else human_study.Choice.RIGHT
        marks = {side: spec[side] in METHODS[:2] for side in ("left", "right")}
        for rater in raters:
            votes.append((rater, pair_id, choice, marks["left"], marks["right"]))
    return votes


@pytest.mark.slow
def test_bradley_terry_restores_order_and_intervals(tmp_path, cfg):
    specs = base_specs(5)
    study = write_study(tmp_path, specs, ranking_votes(specs))
    report = human_study.analyze_study(study, cfg, n_boot=200)
    order = sorted(report["ratings"], key=lambda method: report["ratings"][method]["rank"])
    assert order == list(METHODS)
    for found in report["ratings"].values():
        assert found["ci_low"] is not None and found["ci_low"] <= found["strength"]
        assert found["ci_high"] is not None and found["strength"] <= found["ci_high"]
    assert report["raters_accepted"] == 3
    assert (study / human_study.REPORT).is_file() and (study / human_study.SUMMARY).is_file()
    assert "| место | строка | сила | 95 % ДИ |" in (study / human_study.SUMMARY).read_text()


def test_spammer_is_filtered_and_repeat_measured(tmp_path, cfg):
    specs = []
    for house in range(3):
        specs.append({"house": f"h{house}", "left": "reference", "right": "model",
                      "kind": human_study.PairKind.BASE})
        specs.append({"house": f"h{house}", "left": "reference", "right": "random",
                      "kind": human_study.PairKind.ATTENTION, "expect": "left"})
    specs.append({"house": "h0", "left": "model", "right": "reference",
                  "kind": human_study.PairKind.REPEAT, "repeat_of": 1})
    votes = []
    for number, spec in enumerate(specs, 1):
        pair_id = f"p{number:03d}"
        if spec["kind"] == human_study.PairKind.ATTENTION:
            votes += [("honest", pair_id, "left", None, None),
                      ("spam", pair_id, "right", None, None)]
        elif spec["kind"] == human_study.PairKind.REPEAT:
            votes += [("honest", pair_id, "right", None, None),
                      ("spam", pair_id, "right", None, None)]
        else:
            votes += [("honest", pair_id, "left", None, None),
                      ("spam", pair_id, "right", None, None)]
    study = write_study(tmp_path, specs, votes)
    report = human_study.analyze_study(study, cfg, n_boot=50)
    assert report["raters"]["honest"]["accepted"] is True
    assert report["raters"]["honest"]["repeat_agreement"] == 1.0
    assert report["raters"]["spam"]["accepted"] is False
    assert report["raters"]["spam"]["repeat_agreement"] == 0.0
    assert report["raters_accepted"] == 1
    best = min(report["ratings"], key=lambda method: report["ratings"][method]["rank"])
    assert best == "reference"


def test_spearman_and_auc_follow_metrics(tmp_path, cfg):
    specs = base_specs(5)
    metrics = {
        "reference": {"rules": 0.9, "fid": 50.0, "plan": 1.0},
        "model": {"rules": 0.8, "fid": 100.0, "plan": 1.0},
        "genplan": {"rules": 0.6, "fid": 200.0, "plan": 0.5},
        "random": {"rules": 0.4, "fid": 300.0, "plan": 0.0},
    }
    study = write_study(tmp_path, specs, ranking_votes(specs), metrics)
    report = human_study.analyze_study(study, cfg, tmp_path / "metrics.json", n_boot=50)
    agreement = report["agreement"]
    assert agreement["rules"]["rho"] == pytest.approx(1.0)
    assert agreement["fid"]["rho"] == pytest.approx(1.0) and agreement["fid"]["sign"] == -1
    assert agreement["rules"]["auc"] == pytest.approx(1.0)
    assert agreement["fid"]["auc"] == pytest.approx(1.0)


def test_krippendorff_alpha_perfect_and_random():
    perfect = {f"u{number}": {"a": "left", "b": "left", "c": "left"} for number in range(10)}
    perfect["one"] = {"a": "right"}           # один оценщик — пропуск, α не портит
    assert human_study.krippendorff_alpha(perfect) == pytest.approx(1.0)
    rng = numpy.random.default_rng(3)
    labels = ("left", "right", "tie")
    random = {f"u{number}": {rater: labels[int(rng.integers(3))] for rater in "abcd"}
              for number in range(300)}
    assert abs(human_study.krippendorff_alpha(random)) < 0.1


def test_spearman_and_roc_auc_exact():
    rho, probability = human_study.spearman([1, 2, 3, 4], [1, 2, 3, 4])
    assert rho == pytest.approx(1.0) and probability == pytest.approx(2 / 24)
    rho, _ = human_study.spearman([1, 2, 3, 4], [4, 3, 2, 1])
    assert rho == pytest.approx(-1.0)
    assert human_study.roc_auc([1, 2, 3, 4], [False, False, True, True]) == pytest.approx(1.0)
    assert human_study.roc_auc([4, 3, 2, 1], [False, False, True, True]) == pytest.approx(0.0)
