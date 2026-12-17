from tools import raster_pack


def test_pixels_from_top_left():
    assert raster_pack.metres([10, 20, 40, 50], [100, 100], [10, 6]) == (1, 3, 3, 1.8)


def test_sampling_is_independent_of_directory_order():
    assert raster_pack.sample(range(20)) == raster_pack.sample(reversed(range(20)))
    assert len(set(raster_pack.sample(range(20)))) == 12


def test_unconfirmed_is_not_an_empty_wall(tmp_path):
    import pytest

    (tmp_path / "automatic.json").write_text('{"wall":{}}')
    path = tmp_path / "manual.json"
    path.write_text('{"wall":null}')
    with pytest.raises(ValueError, match="все стены"):
        list(raster_pack.score(tmp_path, path))
