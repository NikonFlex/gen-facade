"""TDD-тесты Блока 4 (gf#862): гибридный русский парсер, стресс-набор и User Override."""

import hashlib
import json
from pathlib import Path

from tools.hybrid.gf862.parser import models, override, parser_data, rules, schema

STRESS_PATH = Path("outputs/gf862/parser/stress_ru100.json")


def _toy_nodes() -> list[schema.RoomNode]:
    return [
        schema.RoomNode("living_front", schema.RoomType.LIVING, schema.WallSide.FRONT, 10.0),
        schema.RoomNode("bed_back", schema.RoomType.BEDROOM, schema.WallSide.BACK, 8.0),
        schema.RoomNode("kitchen_left", schema.RoomType.KITCHEN, schema.WallSide.LEFT, 6.0),
        schema.RoomNode("bath_right", schema.RoomType.BATH, schema.WallSide.RIGHT, 4.0),
        schema.RoomNode("entry_front", schema.RoomType.ENTRY, schema.WallSide.FRONT, 5.0),
        schema.RoomNode("stair_right", schema.RoomType.STAIR, schema.WallSide.RIGHT, 4.0),
        schema.RoomNode("wall_front", schema.RoomType.ANY, schema.WallSide.FRONT, 10.0),
        schema.RoomNode("wall_back", schema.RoomType.ANY, schema.WallSide.BACK, 10.0),
        schema.RoomNode("wall_left", schema.RoomType.ANY, schema.WallSide.LEFT, 8.0),
        schema.RoomNode("wall_right", schema.RoomType.ANY, schema.WallSide.RIGHT, 8.0),
    ]


def test_frozen_stress_ru100_layout_and_zero_template_overlap() -> None:
    doc = json.loads(STRESS_PATH.read_text(encoding="utf-8"))
    assert len(doc["items"]) == 100
    sha_file = STRESS_PATH.with_suffix(".sha256")
    assert sha_file.exists()
    expected = sha_file.read_text(encoding="utf-8").strip().split()[0]
    actual = hashlib.sha256(STRESS_PATH.read_bytes()).hexdigest()
    assert actual == expected

    stress_texts = {parser_data.normalize_text(x["text"]) for x in doc["items"]}
    train_rows, val_rows = parser_data.build_splits(_toy_nodes(), train_n=120, val_n=40)
    data_texts = {parser_data.normalize_text(r.text) for r in [*train_rows, *val_rows]}
    assert stress_texts.isdisjoint(data_texts)


def test_rules_parse_numbers_units_and_ranges() -> None:
    spec = rules.parse_text("Окно в гостиной от 1,8 до 2,4 м; доски с шагом 6 см.")
    widths = [n for n in spec.numbers if n.kind is schema.NumberKind.WIDTH_M]
    spacings = [n for n in spec.numbers if n.kind is schema.NumberKind.SPACING_MM]
    assert len(widths) == 1
    assert widths[0].min_val == 1.8 and widths[0].max_val == 2.4
    assert len(spacings) == 1
    assert spacings[0].min_val == 60.0 and spacings[0].max_val == 60.0
    assert spec.refusal is schema.RefusalCode.NONE


def test_rules_parse_negation_with_exception_scope() -> None:
    spec = rules.parse_text("Без рустов, кроме цоколя.")
    assert spec.has_forbid is True
    assert spec.has_except is True
    assert any(c.polarity is schema.ConstraintPolarity.FORBID for c in spec.clauses)
    assert any(c.polarity is schema.ConstraintPolarity.EXCEPT for c in spec.clauses)


def test_rules_detect_impossible_size_and_conflict() -> None:
    too_wide = rules.parse_text("Сделайте окно шириной 12 метров.")
    assert too_wide.refusal is schema.RefusalCode.IMPOSSIBLE_SIZE

    bad_spacing = rules.parse_text("Рейки с шагом 2 мм.")
    assert bad_spacing.refusal is schema.RefusalCode.IMPOSSIBLE_SIZE

    inverted = rules.parse_text("Ширина окна от 3,0 до 1,5 м.")
    assert inverted.refusal is schema.RefusalCode.IMPOSSIBLE_SIZE

    conflict = rules.parse_text("Без пилястр, но пилястры обязательны.")
    assert conflict.refusal is schema.RefusalCode.CONFLICTING_CLAUSE


def test_models_toy_forward_shapes_and_single_thread() -> None:
    nodes = _toy_nodes()
    pure = models.PureNeuralParser()
    hybrid = models.HybridBinder()
    assert 100_000 <= models.count_parameters(pure) <= 600_000
    assert 30_000 <= models.count_parameters(hybrid) <= 300_000

    feats = parser_data.encode_example("Окно в гостиной 2,0 м.", nodes)
    p_flags, p_links, p_num = pure(feats["ngrams"], feats["chars"], feats["node_feats"])
    assert p_flags.shape == (len(schema.STRUCT_FLAGS),)
    assert p_links.shape == (len(nodes),)
    assert p_num.shape == (1,)

    h_links = hybrid(feats["clause_ngrams"], feats["node_feats"])
    assert h_links.shape == (len(nodes),)


def test_override_masks_only_target_soft_penalty_and_keeps_physics() -> None:
    for kind in schema.OverrideKind:
        case = override.make_paired_case(kind)
        res = override.evaluate_pair(case)
        assert res["target_masked"] is True
        assert res["other_style_kept"] is True
        assert res["physics_blocked_on_bad"] is True
        assert res["passed"] is True
