import pytest

from tools.hybrid.gf85 import agents


def test_decisions_are_blind_to_gold_and_untried_results():
    assert agents.choose([10, 4, 9, 8], [1, 3]) == 3
    with pytest.raises(ValueError):
        agents.choose([1, 2, float("nan")], [2])
    jobs, gold = agents.jobs()
    assert len(set(j["text"] for j in jobs)) == len(jobs) == len(gold) == 90
    assert all(set(j) == {"id", "house", "text"} for j in jobs)
    assert all(
        sorted(gold[j["id"]] for j in jobs if j["house"] == f"h{i:02}") == [1, 2, 3]
        for i in range(1, 31)
    )
    assert agents.question(jobs[0], True) != agents.question(jobs[0], False)
    assert jobs[0]["text"] in agents.question(jobs[0], True)


def test_next_prompt_only_sees_returned_action():
    j = dict(id="j", text="Хочу заменить кровлю", house="h")
    row = dict(input=dict(roof="flat", finish="base"))
    q = agents.follow(j, True, row, 1, 2, "нет выпуска")
    assert "нет выпуска" in q["prompt"] and "Эксперт" in q["prompt"]
    assert q["allowed"] == [1, 3, 4, 5, 6]
    assert "Дизайнер" in agents.follow(j, True, row, 2)["prompt"]


def test_visual_margins_and_raster_depend_on_pixels():
    from tools.hybrid.gf85 import vision

    assert vision.margins([[1, 0, 0, 2, 1, 3], [3, 0, 4, 0, 2, 2]]) == [2, 1, -1]
    with pytest.raises(ValueError):
        vision.margins([[0, 2]])
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2 1">'
        '<rect width="2" height="1" fill="red"/></svg>'
    )
    image = vision.render(svg)
    assert image.size == (224, 224)
    assert image.getpixel((112, 112))[:3] == (255, 0, 0)
    assert image.getpixel((112, 4))[:3] == (255, 255, 255)


def test_replay_catches_altered_prompts_and_scores():
    from tools.hybrid.gf85.verify import verify_round

    prompts = {"j": dict(prompt="test", allowed=[1, 2])}
    row = dict(input=prompts["j"], tokens=10, logits=[0, 0, 1] + [0] * 7, pick=2)
    assert verify_round(prompts, {"j": row}) == 1
    for tamper in [dict(tokens=True), dict(pick=1), dict(logits=[1]), dict(input={})]:
        with pytest.raises(ValueError):
            verify_round(prompts, {"j": {**row, **tamper}})


def test_gallery_only_exports_views_actually_seen(tmp_path):
    import hashlib

    from tools.hybrid.gf85 import vision

    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2 1"/>'
    key = hashlib.sha256(svg.encode()).hexdigest()
    vision.export_views({key: svg}, [key], tmp_path)
    assert (tmp_path / f"{key}.png").read_bytes().startswith(b"\x89PNG")
    with pytest.raises(ValueError):
        vision.export_views({key: svg + " "}, [key], tmp_path)


def test_pack_validates_views(tmp_path):
    import json
    import zipfile

    from tools.hybrid.gf85 import pack

    for name in pack.FILES:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("test")
    doc = dict(records=[dict(views=[[dict(key="../private")]])])
    (tmp_path / "data.json").write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        pack.build(tmp_path, tmp_path / "bad.zip")
    key = "a" * 64
    doc["records"][0]["views"] = [[dict(key=key)]]
    (tmp_path / "data.json").write_text(json.dumps(doc))
    (tmp_path / "views").mkdir()
    (tmp_path / "views" / f"{key}.png").write_bytes(b"image")
    pack.build(tmp_path, tmp_path / "ok.zip")
    with zipfile.ZipFile(tmp_path / "ok.zip") as z:
        assert f"site/views/{key}.png" in z.namelist()
        assert "start.py" in z.namelist()
        assert not any(name.endswith(".zip") for name in z.namelist())
