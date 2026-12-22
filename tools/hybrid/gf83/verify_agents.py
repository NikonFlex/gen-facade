"""Независимая проверка всех 24 решений Qwen и правил в outputs/gf83/agents.json (без torch)."""

import json
from pathlib import Path

from tools.hybrid.gf83 import agents

PLAY_KEYS = ("role", "action", "trial", "label", "feedback")


def _load_json(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(f"Не найден файл: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _verify_local_menu(key: str, house: dict, local_house: dict) -> None:
    if local_house.get("id") != house.get("id"):
        raise ValueError(f"{key}: несовпадение id в local/{key}.json")
    if local_house.get("project") != house.get("project"):
        raise ValueError(f"{key}: несовпадение project в local/{key}.json")
    by_label = {t["label"]: t for t in local_house.get("trials", [])}
    row_by_label = {t["label"]: t for t in house.get("trials", [])}
    for label, _ in agents.MENUS[key]:
        if label not in row_by_label or label not in by_label:
            raise ValueError(f"{key}: отсутствует пункт меню {label!r} в rows или local")
        if by_label[label] != row_by_label[label]:
            raise ValueError(f"{key}: расхождение пробы {label!r} между rows и local")


def _verify_step(
    key: str,
    mode: str,
    house: dict,
    menu: list[tuple[int, str]],
    history: list[dict],
    step: dict,
    role: str,
) -> None:
    tag = f"{key}/{mode}[{len(history)}]"
    tokens = step.get("tokens")
    if (
        isinstance(tokens, bool)
        or not isinstance(tokens, int)
        or not 1 <= tokens <= agents.MAX_TOKENS
    ):
        raise ValueError(f"{tag}: некорректное число tokens={tokens!r}")
    expected_prompt = agents.prompt(house, menu, history, role)
    if step.get("prompt") != expected_prompt:
        raise ValueError(f"{tag}: несовпадение prompt")
    used = [r["action"] for r in history]
    expected_action = agents.pick(step["logits"], len(menu), used)
    if step.get("action") != expected_action:
        raise ValueError(f"{tag}: несовпадение action ({step.get('action')} != {expected_action})")
    expected_play = agents.play(house, menu, expected_action, role)
    for field in PLAY_KEYS:
        if step.get(field) != expected_play[field]:
            raise ValueError(
                f"{tag}: несовпадение {field} ({step.get(field)!r} != {expected_play[field]!r})"
            )


def verify_all(root: Path = agents.ROOT) -> dict:
    """Перепроверяет все 24 решения модели, шаги правил и совпадение 6 проб меню с local/."""
    old_root = agents.ROOT
    agents.ROOT = root
    try:
        entries, expected_traces = agents.initialize()
    finally:
        agents.ROOT = old_root

    recorded = _load_json(root / "agents.json")
    traces = recorded.get("traces")
    if not isinstance(traces, dict) or set(traces) != set(agents.MENUS):
        raise ValueError("Неполный или лишний состав домов в agents.json")

    entry_map: dict[tuple[str, str], tuple[dict, list, tuple]] = {}
    for house, menu, _run, roles in entries:
        mode = "solo" if roles == agents.SOLO else "team"
        entry_map[(house["id"], mode)] = (house, menu, roles)

    decisions = 0
    for key in agents.MENUS:
        house = _load_json(root / "rows" / f"{key}.json")
        local_house = _load_json(root / "local" / f"{key}.json")
        _verify_local_menu(key, house, local_house)
        if traces[key].get("rules") != expected_traces[key]["rules"]:
            raise ValueError(f"{key}: несовпадение шагов правил")

        for mode in ("solo", "team"):
            src_house, menu, roles = entry_map[(key, mode)]
            run = traces[key].get(mode)
            if not isinstance(run, list) or len(run) != len(roles):
                raise ValueError(f"{key}/{mode}: ожидалось {len(roles)} решений")
            history: list[dict] = []
            for idx, step in enumerate(run):
                _verify_step(key, mode, src_house, menu, history, step, roles[idx])
                history.append(step)
                decisions += 1

    return {"ok": True, "houses": len(agents.MENUS), "decisions": decisions}


def main() -> None:
    summary = verify_all(agents.ROOT)
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
