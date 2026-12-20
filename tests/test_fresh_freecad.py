"""F16. Контроль осей снаружи, дублирующихся обводок и масштаба."""
import pytest
import shapely


def test_repeated_fill_preserves_scale_and_flips_page_y():
    from tools.hybrid.fresh.fc_plans import bearing

    ring=[(1,1),(3,1),(3,2),(2,2),(2,3),(1,3)]
    def path(seq):
        return dict(fill=[k/255 for k in (220,148,35)],
                    items=[('l',a,b) for a,b in zip(seq,seq[1:]+seq[:1],strict=True)])
    solid,unique=bearing([path(ring),path(ring)])
    s=.05*25.4/72
    assert unique==1 and solid.area==pytest.approx(3*s*s)
    assert solid.covers(shapely.Point(1.5*s,1.5*s))
    assert not solid.covers(shapely.Point(1.5*s,.5*s))
    with pytest.raises(ValueError):
        bearing([])


def test_cardinal_order_at_four_outside_views_and_corner_guard():
    from tools.hybrid.fresh.fc_plans import gaps

    wall=shapely.box(0,0,9,7)-shapely.box(.38,.38,8.62,6.62)
    for cut in [(1,-1,2,1),(8,2,10,4),(1,6,2,8),(-1,2,1,4)]:
        wall-=shapely.box(*cut)
    assert gaps(wall)==dict(N=[[1.,2.]],W=[[2.,4.]],S=[[7.,8.]],E=[[3.,5.]])
    with pytest.raises(ValueError):
        gaps(wall-shapely.box(0,0,.4,.4))


def test_compare_every_edge_and_unmatched_gap_including_same_width_shift():
    from tools.hybrid.fresh.fc_mesh import compare

    a=dict(gaps={'N':[[1.,2.]],'E':[]},extent=[9.,7.])
    b=dict(gaps={'N':[[1.003,2.003]],'E':[]},extent=[9.,7.])
    r=compare(a,b)
    assert r['max_mm']==pytest.approx(3.) and not r['same']
    assert compare(a,a)['same']
    b['gaps']['E']=[[3.,4.]]
    r=compare(a,b)
    assert not r['same'] and r['max_mm'] is None


def block(x,y,x1,y1):
    import numpy as np

    p=np.array([[a,b,c] for c in (0.,1.) for a,b in [(x,y),(x1,y),(x1,y1),(x,y1)]])
    quads=[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
    return p[[tri for a,b,c,d in quads for tri in ((a,b,c),(c,d,a))]]


def test_brick_course_contacts_do_not_seal_window():
    import numpy as np

    from tools.hybrid.fresh.od_rooms import section

    mesh=np.concatenate([block(0,0,4,1),block(0,1,1,2),block(3,1,4,2),block(0,2,4,3)])
    assert section(mesh,.5).area==pytest.approx(12.)
    from tools.hybrid.fresh.fc_section import filled

    solid=filled(mesh,.5,np.repeat(np.arange(4),12))
    assert solid.area==pytest.approx(10.)
    assert not solid.contains(shapely.Point(2.,1.5))
    assert solid.contains(shapely.Point(.5,1.5))
    assert filled(mesh[:,::-1],.5,np.repeat(np.arange(4),12)).equals(solid)


def test_multi_body_profile_requires_face_to_body_map():
    from tools.hybrid.fresh.fc_section import filled

    with pytest.raises(ValueError):
        filled(block(0,0,1,1),.5,[1])


def test_sidelight_assignment_checks_interior_of_frame_and_both_handednesses():
    from tools.hybrid.fresh.fc_entry import sidelight

    for side,x in [('left',.1),('right',1.1)]:
        outer=shapely.box(0,0,1.4,2.4)-shapely.box(.05,.05,1.35,2.36)
        insert=shapely.box(x,.25,x+.2,2.05)
        top=shapely.box(.1,2.15,1.3,2.3)
        assert sidelight([outer,top,insert])==dict(side=side,width_mm=200.)
        with pytest.raises(ValueError):
            sidelight([top,insert])


def test_plan_and_elevation_pairing_requires_both_edges_of_each_window():
    from tools.hybrid.fresh.fc_entry import frame_pairs

    frames=frame_pairs([1.,2.,4.,5.],2)
    assert frames==[(1.,2.),(4.,5.)]
    with pytest.raises(ValueError):
        frame_pairs([1.,2.,4.],2)


def test_datum_uses_both_ends_of_frame_and_retains_disputed_base():
    from tools.hybrid.fresh.fc_datum import vertical

    coords=[(15,100,145),(45,100,145)]
    bottom,top=vertical(coords,(15,45),[165,165.2])
    assert bottom==pytest.approx(.7055556,abs=1.e-6)
    assert top==pytest.approx(2.2930556,abs=1.e-6)
    with pytest.raises(ValueError):
        vertical([(15,100,145),(45,100,148)],(15,45),[165,165.2])
    with pytest.raises(ValueError):
        vertical(coords,(15,45),[165])


def test_window_has_independent_head_and_sill_above_local_base():
    from tools.hybrid.fresh.fc_datum import opening

    block=shapely.box(0,.955,2,2.56)
    head=shapely.box(0,2.495,.95,2.87)|shapely.box(1.05,2.495,2,2.87)
    clad=shapely.box(0,.262,2,.955)|shapely.box(0,.955,.065,2.4)
    assert opening(block,head,clad)==pytest.approx((.955,2.495,.95))
    with pytest.raises(ValueError):
        opening(block,shapely.box(3,2,4,3),clad)


def test_sill_probe_rejects_step_off_the_centreline():
    from tools.hybrid.fresh.fc_datum import opening

    block=shapely.box(0,.955,2,2.56)
    head=shapely.box(0,2.495,2,2.87)
    clad=shapely.box(0,.262,2,.955)|shapely.box(.3,.955,.6,1.05)
    with pytest.raises(ValueError,match='ступень'):
        opening(block,head,clad)
