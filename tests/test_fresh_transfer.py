"""F15. Входы и контроль среза на выдуманной ступенчатой стене."""
import pytest


def wall():
    return {'4':[{},dict(full_wkt='POLYGON ((-1 -1, 4 -1, 4 2, 2 2, 2 4, -1 4, -1 -1))')]}


def examples():
    return [dict(host=4,level=1,level_z=10.,origin=10.,box=box) for box in
            [[-.5,10.2,.5,11.8],[.8,10.2,1.3,11.8],[2.5,10.2,3.8,11.9],
             [-.5,12.,.5,13.8]]]


def test_slice_removes_hidden_and_respects_host_local_origin():
    from tools.hybrid.fresh.od_given import prepare

    plan,answer=prepare(examples(),wall(),1.2)
    assert plan==[dict(length=5.,level=0,windows=[
        dict(offset=1.,width=1.),dict(offset=2.05,width=.5),dict(offset=4.15,width=1.3)])]
    assert len(answer['bounds'])==3 and answer['total']==4
    alt=examples()[:-1]
    alt[0]['box'][1]=9.6
    alt[1]['box'][3]=13.1
    assert prepare(alt[::-1],wall(),1.2)[0]==plan
    assert prepare(examples(),wall(),2.)[0]==[]
    with pytest.raises(ValueError,match='перекрываются'):
        prepare([*examples(),examples()[0]],wall(),1.2)


def test_one_prediction_outside_wall_rejects_all_others_of_same_row():
    from tools.hybrid.fresh.od_given import prepare
    from tools.hybrid.fresh.od_predict import assess

    plan,answer=prepare(examples(),wall(),1.2)
    pred=[answer['bounds'] for _ in range(3)]
    result=assess(plan,answer,pred,1.2)
    assert result['mae']==pytest.approx(0)
    assert result['visible75']==1
    assert result['full75']==pytest.approx(4/5)
    assert result['checked75']==pytest.approx(result['full75'])
    assert result['refused']==0
    pred[0]=[[90.,91.],pred[0][1],[.2,2.1]]
    pred[1]=[[1.25,1.8],pred[1][1],pred[1][2]]
    result=assess(plan,answer,pred,1.2)
    assert result['refused']==2 and result['kept']==2
    assert result['wall']==result['plane']==1
    assert result['checked75']==pytest.approx(4/15)
    assert result['mae']==pytest.approx((.2+1.05)*1000/12)


def test_prediction_api_reads_only_queried_heights_in_each_pass():
    import torch

    from tools.hybrid.fresh.completion import Network
    from tools.hybrid.fresh.od_given import prepare
    from tools.hybrid.fresh.od_predict import predict

    rows,answer=prepare(examples(),wall(),1.2)
    nets=dict(set=Network('set').eval())
    inputs=answer['bounds']
    scores=predict(nets,rows,inputs,(3.,False))
    for j in range(len(inputs)):
        altered=inputs.copy()
        altered[j]=[-8.,11.]
        other=predict(nets,rows,altered,(3.,False))
        for name,y in scores.items():
            mask=torch.arange(len(inputs))!=j
            assert torch.equal(y[mask],other[name][mask])
        assert not torch.equal(other['copy'][j],scores['copy'][j])
        assert torch.equal(other['set_none'],scores['set_none'])


def test_float32_endpoint_does_not_count_as_section_crossing():
    import numpy as np

    from tools.hybrid.fresh.od_given import prepare
    from tools.hybrid.fresh.od_predict import assess

    plan,answer=prepare(examples(),wall(),.9)
    pred=np.full((3,3,2),[.9,2.1],dtype=np.float32)
    assert assess(plan,answer,pred,.9)['plane']==6
    pred[:,:,0]=.89999
    assert assess(plan,answer,pred,.9)['plane']==0


def test_missed_wrong_row_cannot_raise_fixed_denominator_metric():
    from tools.hybrid.fresh.od_given import prepare
    from tools.hybrid.fresh.od_predict import assess

    windows=examples()[:2]+[dict(examples()[2],host=5)]
    plan,answer=prepare(windows,dict(wall(),**{'5':wall()['4']}),1.2)
    pred=[[o.copy() for o in answer['bounds']] for _ in windows]
    pred[0][2]=[1.9,2.4]
    pred[1][0]=[-.2,1.8]
    r=assess(plan,answer,pred,1.2)
    assert r['checked75']>r['full75']
    assert r['retained75']==pytest.approx(r['full75'])
    assert r['negative']==1


def test_vertical_corridor_checks_inside_of_opening_not_just_jambs():
    import shapely

    from tools.hybrid.fresh.od_corridor import corridor

    contour=shapely.box(-1,-.2,5,4)-shapely.box(.2,2.1,.4,3.8)-shapely.box(.3,-.2,.7,.5)
    check=dict(wall=contour.wkt,x=-1,z=0.)
    assert corridor(check,(1.,2.),1.2)==pytest.approx((.5,2.1))
    assert corridor(check,(2.,3.),1.2)==pytest.approx((-.2,4.))
    with pytest.raises(ValueError):
        corridor(check,(1.,2.),2.2)


def test_rectification_meets_both_bounds_and_minimizes_displacement():
    import numpy as np

    from tools.hybrid.fresh.od_corridor import correct

    values=np.array([[[1.,.8],[.9,1.3],[-.1,3.1],[.6,1.4]]])
    limits=np.array([[0.,2.],[0.,2.],[.2,2.],[.8,1.]])
    out,failed=correct(values,limits,.9)
    assert np.allclose(out[0],[[.75,1.05],[.899,1.3],[.2,2.],[.6,1.4]])
    assert failed.tolist()==[False,False,False,True]


def test_corridor_shared_right_edge_has_same_precision_as_input():
    import shapely

    from tools.hybrid.fresh.od_corridor import corridor

    check=dict(wall=shapely.box(0.,0.,1.51765,2.4).wkt,x=0.,z=0.)
    assert corridor(check,(.3,1.5176500000000002),1.2)==pytest.approx((0.,2.4))
    with pytest.raises(ValueError):
        corridor(check,(.3,1.51766),1.2)


def test_uniform_domain_centre_uses_area_and_stays_within_bounds():
    import numpy as np

    from tools.hybrid.fresh.od_corridor import MARGIN
    from tools.hybrid.fresh.od_silhouette import centre

    a,b=centre(0.,2.,1.)
    assert a+b==pytest.approx(2)
    assert a<(1-MARGIN)/2
    # В треугольной области ограничения на высоту центр в трети от прямого угла.
    assert centre(0.,.39,.2)==pytest.approx((.03,.36))
    assert np.isfinite(centre(.5,1.3,1.1)).all()
    with pytest.raises(ValueError):
        centre(0.,.29,.2)


def test_other_wall_baseline_exact_mean_excludes_own_and_reprojects():
    import numpy as np

    from tools.hybrid.fresh.od_geometry_control import exchange

    limits=np.array([[0.,2.],[0.,3.],[0.,1.5]])
    values=np.array([[.4,1.9],[.1,2.4],[.2,1.4]])
    goal=values.copy()
    result=exchange(values,limits,goal,1.)
    # Считаем шесть направленных переносов, включая повторные после обрезки.
    assert result['mae']==pytest.approx(1000*(.4+.7+.8+1.1+.3+.2)/12)
    assert result['pairs']==6
