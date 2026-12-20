from tools.hybrid.fresh.d39 import catalog


def test_catalog():
    kinds, styles = catalog()
    assert len(kinds) == 25
    assert sum(bool(m["svg"]) for m in kinds.values()) == 22
    assert len({m["grain"] for m in kinds.values()}) == 12
    assert len(styles) == 12
    assert sum(len(s["theme"]) for s in styles.values()) == 36
    for s in styles.values():
        for group in s["palette"].values():
            assert set(group) <= kinds.keys()
        for theme in s["theme"]:
            assert set(theme["colors"]) == {"main", "roof", "accent", "plinth", "trim"}
            assert theme["accent_trim"].startswith("#")
