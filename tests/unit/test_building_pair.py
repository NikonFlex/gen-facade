from tools import building_pair


def test_wall_local_x_and_storey():
    panel = dict(kind="window", normal=[0, -1, 0], points=[(-4, -2, 4), (-3, -2, 5)])
    box = building_pair.project(panel, (0, -1), -5, 3)
    assert (box.x_m, box.w_m, box.y_m, box.floor) == (1, 1, 4, 2)


def test_mesh_hides_upper_windows():
    from genfacade import config
    from genfacade.train import tokens

    data = dict(levels=2, roof="flat", pitch=0, walls=[(-5, -4, 0), (5, 4, 6)],
                panels=[dict(kind="window", normal=[0, -1, 0],
                             points=[(-4, -4, y), (-3, -4, y + 1)]) for y in (4, 1)])
    sheet = building_pair.extract(data, config.load())
    assert [w.side.length_m for w in sheet.facades] == [10, 8, 10, 8]
    wall = sheet.facades[0]
    assert [e.floor for e in wall.elements] == [1, 2]
    assert len(wall.side.openings) == 1
    assert not tokens.bare(sheet).facades[0].elements
