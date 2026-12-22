"""Тесты одностраничной сводки brief.py для пилота GF7 (только синтетика)."""

import json
import re
from pathlib import Path

import pytest

from tools.hybrid.gf7 import brief


def _make_project(
    width: float = 2.0,
    b: float = 0.3,
    t: float = 2.3,
    level: float = 3.0,
) -> dict:
    return {
        "input": {
            "level": level,
            "roles": ["street", "side", "garden", "side"],
            "rooms": [{"id": "1-1", "use": "living", "wall": 2, "floor": 1, "from": 0, "to": 6}],
            "fixed": [[{"kind": "window", "u": 3.0, "width": width, "b": b, "t": t}]],
        }
    }


def _make_synthetic_bundle(
    tmp_path: Path,
    *,
    ci_fixed_low: float = 1.5,
    ci_keyword_low: float = -0.4,
    ci_blind: tuple[float, float, float] = (0.32, -0.2, 0.9),
    first_demo: str | None = "h14",
    level: float = 3.0,
    base_b: float = 0.3,
    next_b: float = 0.15,
) -> brief.BriefPaths:
    top = base_b + 2.0
    results = {
        "jobs_count": 36,
        "houses_count": 12,
        "summary": "Сводка синтетики",
        "methods": {
            "agent": {
                "id": "agent",
                "label": "Qwen (агент)",
                "mean": 6.42,
                "improved": 20,
                "improved_rate": 0.5556,
                "ge_5": 11,
                "ge_5_rate": 0.3056,
                "refusals": 14,
                "switches": 5,
                "distinct_geometries": 22,
                "houses_three_useful": 0,
                "goal_accuracy": 0.8889,
                "by_goal": {
                    "light": {"mean": 9.1, "improved": 10, "ge_5": 5, "count": 12},
                    "privacy": {"mean": 0.0, "improved": 0, "ge_5": 0, "count": 12},
                    "garden": {"mean": 10.16, "improved": 10, "ge_5": 6, "count": 12},
                },
                "by_subgroup": {
                    "direct": {"correct": 12, "count": 12, "accuracy": 1.0},
                    "indirect": {"correct": 11, "count": 12, "accuracy": 0.9167},
                    "distract": {"correct": 9, "count": 12, "accuracy": 0.75},
                },
            },
            "fixed": {
                "id": "fixed",
                "label": "Универсальный алгоритм",
                "mean": 3.12,
                "improved": 15,
                "improved_rate": 0.4167,
                "ge_5": 6,
                "ge_5_rate": 0.1667,
                "refusals": 12,
                "switches": 0,
                "distinct_geometries": 12,
                "houses_three_useful": 0,
                "by_goal": {
                    "light": {"mean": 4.2, "improved": 8, "ge_5": 3, "count": 12},
                    "privacy": {"mean": 0.0, "improved": 0, "ge_5": 0, "count": 12},
                    "garden": {"mean": 5.16, "improved": 7, "ge_5": 3, "count": 12},
                },
            },
            "keyword": {
                "id": "keyword",
                "label": "Правила по тексту",
                "mean": 4.88,
                "improved": 16,
                "improved_rate": 0.4444,
                "ge_5": 8,
                "ge_5_rate": 0.2222,
                "refusals": 16,
                "switches": 0,
                "distinct_geometries": 19,
                "houses_three_useful": 0,
                "goal_accuracy": 0.6389,
                "by_goal": {
                    "light": {"mean": 7.4, "improved": 9, "ge_5": 4, "count": 12},
                    "privacy": {"mean": 0.0, "improved": 0, "ge_5": 0, "count": 12},
                    "garden": {"mean": 7.24, "improved": 7, "ge_5": 4, "count": 12},
                },
                "by_subgroup": {
                    "direct": {"correct": 10, "count": 12, "accuracy": 0.8333},
                    "indirect": {"correct": 7, "count": 12, "accuracy": 0.5833},
                    "distract": {"correct": 6, "count": 12, "accuracy": 0.5},
                },
            },
            "blind": {
                "id": "blind",
                "label": "Без обратной связи",
                "mean": 6.1,
                "improved": 19,
                "improved_rate": 0.5278,
                "ge_5": 10,
                "ge_5_rate": 0.2778,
                "refusals": 15,
                "switches": 0,
                "distinct_geometries": 21,
                "houses_three_useful": 0,
                "goal_accuracy": 0.8889,
                "by_goal": {
                    "light": {"mean": 8.9, "improved": 10, "ge_5": 5, "count": 12},
                    "privacy": {"mean": 0.0, "improved": 0, "ge_5": 0, "count": 12},
                    "garden": {"mean": 9.4, "improved": 9, "ge_5": 5, "count": 12},
                },
            },
            "oracle": {
                "id": "oracle",
                "label": "Эталонная цель",
                "mean": 7.05,
                "improved": 22,
                "improved_rate": 0.6111,
                "ge_5": 12,
                "ge_5_rate": 0.3333,
                "refusals": 11,
                "switches": 0,
                "distinct_geometries": 24,
                "houses_three_useful": 0,
                "goal_accuracy": 1.0,
                "by_goal": {
                    "light": {"mean": 10.2, "improved": 11, "ge_5": 6, "count": 12},
                    "privacy": {"mean": 0.0, "improved": 0, "ge_5": 0, "count": 12},
                    "garden": {"mean": 10.95, "improved": 11, "ge_5": 6, "count": 12},
                },
            },
        },
        "paired_ci": {
            "agent_vs_fixed": {"mean": 3.3, "low": ci_fixed_low, "high": 5.1, "n_houses": 12},
            "agent_vs_keyword": {
                "mean": 1.54,
                "low": ci_keyword_low,
                "high": 3.2,
                "n_houses": 12,
            },
            "agent_vs_blind": {
                "mean": ci_blind[0],
                "low": ci_blind[1],
                "high": ci_blind[2],
                "n_houses": 12,
            },
            "agent_vs_oracle": {"mean": -0.63, "low": -1.5, "high": 0.0, "n_houses": 12},
            "blind_vs_keyword": {"mean": 1.22, "low": -0.3, "high": 2.9, "n_houses": 12},
        },
        "all9": {
            "mean": 7.8,
            "improved": 22,
            "ge_5": 14,
            "by_goal": {"light": 11.4, "privacy": 0.0, "garden": 12.0},
        },
    }

    web_data = {
        "summary": "Сводка синтетики",
        "methods": [],
        "houses": [
            {
                "id": "h01",
                "title": "h01 · Минимализм",
                "base": {
                    "project": _make_project(2.0, base_b, top, level=level),
                    "result": {"living": 400.0, "privateRays": 6.0, "garden": 4.0},
                },
                "jobs": [
                    {
                        "goal": "light",
                        "text": "Светлее",
                        "runs": {
                            "agent": {
                                "goal": "light",
                                "second": "light",
                                "score": 8.5,
                                "steps": [
                                    {
                                        "id": 0,
                                        "label": "+30",
                                        "ok": True,
                                        "accepted": True,
                                        "score": 8.5,
                                        "project": _make_project(2.3, base_b, top, level=level),
                                        "result": {
                                            "living": 434.0,
                                            "privateRays": 6.0,
                                            "garden": 4.6,
                                        },
                                    }
                                ],
                            }
                        },
                    },
                    {
                        "goal": "privacy",
                        "text": "Приватнее",
                        "runs": {
                            "agent": {
                                "goal": "privacy",
                                "second": "privacy",
                                "score": 0.0,
                                "steps": [
                                    {
                                        "id": 3,
                                        "label": "+40",
                                        "ok": False,
                                        "accepted": False,
                                        "score": 0.0,
                                        "project": None,
                                        "reason": "свет",
                                    }
                                ],
                            }
                        },
                    },
                    {
                        "goal": "garden",
                        "text": "В сад",
                        "runs": {
                            "agent": {
                                "goal": "garden",
                                "second": "garden",
                                "score": 13.75,
                                "steps": [
                                    {
                                        "id": 7,
                                        "label": "Панорама",
                                        "ok": True,
                                        "accepted": True,
                                        "score": 13.75,
                                        "project": _make_project(2.2, next_b, top, level=level),
                                        "result": {
                                            "living": 420.0,
                                            "privateRays": 6.0,
                                            "garden": 4.55,
                                        },
                                    }
                                ],
                            }
                        },
                    },
                ],
            }
        ],
    }

    transfer_results = {
        "houses_count": 36,
        "jobs_count": 108,
        "methods": {
            "blind": {
                "id": "blind",
                "label": "Qwen · выбор цели",
                "mean": 7.1,
                "improved": 64,
                "improved_rate": 0.5926,
                "ge_5": 35,
                "houses_three_useful": 4,
                "goal_accuracy": 0.8889,
            },
            "fixed": {
                "id": "fixed",
                "label": "Универсальный алгоритм",
                "mean": 3.5,
                "improved": 42,
                "improved_rate": 0.3889,
                "ge_5": 18,
                "houses_three_useful": 0,
            },
            "keyword": {
                "id": "keyword",
                "label": "Правила по тексту",
                "mean": 5.2,
                "improved": 51,
                "improved_rate": 0.4722,
                "ge_5": 24,
                "houses_three_useful": 2,
                "goal_accuracy": 0.6389,
            },
            "oracle": {
                "id": "oracle",
                "label": "Эталонная цель",
                "mean": 7.9,
                "improved": 70,
                "improved_rate": 0.6481,
                "ge_5": 39,
                "houses_three_useful": 5,
                "goal_accuracy": 1.0,
            },
        },
        "all9": {
            "mean": 8.4,
            "improved": 73,
            "ge_5": 44,
            "by_goal": {"light": 11.2, "privacy": 3.3, "garden": 10.7},
            "reachable_by_goal": {"light": 32, "privacy": 7, "garden": 34},
            "houses_three_reachable": 8,
            "houses_three_distinct_reachable": 6,
        },
        "first_three_useful_blind": first_demo,
        "summary": "Перенос синтетика",
    }

    transfer_data = {
        "summary": "Перенос синтетика",
        "methods": [],
        "houses": [
            {
                "id": "h14",
                "title": "h14 · Дом",
                "base": web_data["houses"][0]["base"],
                "jobs": [],
            }
        ],
    }

    paths = brief.BriefPaths(
        results=tmp_path / "results.json",
        data=tmp_path / "web" / "data.json",
        transfer_results=tmp_path / "transfer" / "results.json",
        transfer_data=tmp_path / "web" / "transfer" / "data.json",
        out=tmp_path / "web" / "brief.html",
    )
    for path, payload in (
        (paths.results, results),
        (paths.data, web_data),
        (paths.transfer_results, transfer_results),
        (paths.transfer_data, transfer_data),
    ):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return paths


def test_build_brief_renders_russian_copy_without_jargon_or_js(tmp_path: Path) -> None:
    paths = _make_synthetic_bundle(tmp_path)
    out = brief.build_brief(paths)
    html = out.read_text(encoding="utf-8")

    # No JS or external resources
    assert "<script" not in html.lower()
    assert "<link" not in html.lower()
    assert "http://" not in html
    assert "A4 portrait" in html
    assert "<svg" in html

    # Clean Russian method names and no English codes/jargon in visible text
    body_text = re.sub(r"<[^>]+>", " ", html.split("</style>", 1)[1])
    assert "Qwen3-4B · INT8" in body_text
    assert "Первичный опыт" in body_text
    assert "Верно определено целей" in body_text
    assert "Домов с тремя разными улучшениями" in body_text
    assert "Обзор" in body_text
    assert "сокращение числа лучей" in body_text
    assert "площадь окон гостиных в сад" in body_text
    assert "приближение" in body_text
    assert "108 проверок" in body_text
    assert "ни одна из 9 проверок" not in body_text
    assert "Qwen без перепланирования" in body_text
    assert "Алгоритм без текста" in body_text
    assert "Словарь" in body_text
    assert "Заданная цель" in body_text
    for forbidden in (
        "защита GF6",
        "бюджет",
        "отвл.",
        "артефакт",
        " vs ",
        "fixed",
        "keyword",
        "agent",
        "blind",
        "угадал",
        "Приватн.",
    ):
        assert forbidden not in body_text

    # Uses houses_three_distinct_reachable (6), not houses_three_reachable (8)
    assert "6 из 36" in body_text
    assert "8 из 36" not in body_text

    # Key numbers and descriptive CI units
    assert "32 из 36" in body_text
    assert "23 из 36" in body_text
    assert "п.п." in body_text
    assert "описательн" in body_text.lower()
    assert "повтор" in body_text.lower()
    assert "трижды" in body_text.lower() or "3 раза" in body_text.lower()

    # Links with hashes
    assert "https://nikusya-vps--8867.getbb.app/" in html
    assert "https://nikusya-vps--8867.getbb.app/#h01/garden/agent/3" in html
    assert "https://nikusya-vps--8867.getbb.app/transfer/" in html
    assert "https://nikusya-vps--8867.getbb.app/transfer/#h14/garden/blind/3" in html


def test_svg_uses_project_level_for_second_floor(tmp_path: Path) -> None:
    paths = _make_synthetic_bundle(tmp_path, level=3.3, base_b=3.6, next_b=3.45)
    html = brief.build_brief(paths).read_text(encoding="utf-8")
    # 3.6 - 3.3 = 0.30 m (30 cm), 3.45 - 3.3 = 0.15 m (15 cm)
    assert "низ 30 см" in html
    assert "низ 15 см" in html
    assert "низ 60 см" not in html


def test_find_window_pair_prefers_garden_wall_and_compacts_title() -> None:
    house = {
        "id": "h12",
        "title": "h12 · Шведская дача (Поперечный коридор и гостиная в выступе)",
        "base": {
            "project": {
                "input": {
                    "level": 3.0,
                    "roles": ["side", "garden"],
                    "fixed": [
                        [{"kind": "window", "u": 1.0, "width": 1.3, "b": 0.3, "t": 2.6}],
                        [{"kind": "window", "u": 2.3, "width": 1.3, "b": 0.3, "t": 2.6}],
                    ],
                }
            }
        },
        "jobs": [
            {
                "goal": "garden",
                "runs": {
                    "agent": {
                        "score": 23.08,
                        "steps": [
                            {
                                "accepted": True,
                                "project": {
                                    "input": {
                                        "fixed": [
                                            [
                                                {
                                                    "kind": "window",
                                                    "u": 1.0,
                                                    "width": 1.6,
                                                    "b": 0.3,
                                                    "t": 2.6,
                                                }
                                            ],
                                            [
                                                {
                                                    "kind": "window",
                                                    "u": 2.3,
                                                    "width": 1.6,
                                                    "b": 0.3,
                                                    "t": 2.6,
                                                }
                                            ],
                                        ]
                                    }
                                },
                            }
                        ],
                    }
                },
            }
        ],
    }
    b_op, n_op, goal, role = brief._find_window_pair(house)
    assert goal == "garden"
    assert role == "garden"
    assert b_op["u"] == 2.3
    assert n_op["width"] == 1.6
    assert brief._compact_title(house["title"]) == "h12 · Шведская дача"


def test_verdict_covers_win_loss_equal_and_unclear(tmp_path: Path) -> None:
    win = _make_synthetic_bundle(
        tmp_path / "win", ci_fixed_low=0.5, ci_keyword_low=0.2, ci_blind=(0.8, 0.1, 1.5)
    )
    h_win = brief.build_brief(win).read_text(encoding="utf-8")
    assert "Выигрыш Qwen подтверждён" in h_win
    assert "перепланирование помогло" in h_win.lower()

    loss = _make_synthetic_bundle(
        tmp_path / "loss", ci_fixed_low=0.5, ci_keyword_low=-0.1, ci_blind=(-0.8, -1.5, -0.1)
    )
    h_loss = brief.build_brief(loss).read_text(encoding="utf-8")
    assert "не подтверждён" in h_loss
    assert "проиграло" in h_loss.lower()

    eq = _make_synthetic_bundle(
        tmp_path / "eq",
        ci_fixed_low=0.5,
        ci_keyword_low=-0.1,
        ci_blind=(0.0, 0.0, 0.0),
        first_demo=None,
    )
    h_eq = brief.build_brief(eq).read_text(encoding="utf-8")
    assert "совпало" in h_eq.lower() or "равн" in h_eq.lower()
    assert "нет дома с тремя разными" in h_eq.lower()


def test_build_brief_fails_on_missing_input(tmp_path: Path) -> None:
    paths = brief.BriefPaths(
        results=tmp_path / "missing.json",
        data=tmp_path / "data.json",
        transfer_results=tmp_path / "t.json",
        transfer_data=tmp_path / "td.json",
        out=tmp_path / "brief.html",
    )
    with pytest.raises(FileNotFoundError):
        brief.build_brief(paths)
