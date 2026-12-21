"""Сборка исследовательской студии без сети и внешней поставки Three.js."""

from tools.hybrid.fresh import synthetic


def test_studio25(tmp_path):
    for name in ("three.module.js", "TextureUtils.js", "GLTFExporter.js", "three-license.txt"):
        (tmp_path / name).write_text("")
    page = synthetic.assemble({"houses": []}, tmp_path, studio25=True)
    for marker in ('id="part21"', 'id="save25"', 'id="load25"', 'id="glb"', 'id="plot25"'):
        assert page.count(marker) == 1
    assert "gf-project25" in page
    assert "/*SCRIPT*/" not in page
    for marker in ('href="gallery/"', 'href="registry/"', 'id="choices30"', 'id="compat30"'):
        assert page.count(marker) == 1
    assert "gf-compat28" in page
    assert "gf-variants210" in page
