"""Новые процедурные задачи F14. Без доступа к собранным домам."""
import numpy
import pytest


def test_generated_projects_replay_and_validate_each_of_four_sides():
    from tools.hybrid.fresh.apertures import generate, validate

    for source in ('train','validation','shift'):
        x,y = generate(source, 19)
        assert numpy.array_equal(x,generate(source,19)[0])
        assert x[:,1].min() == 0
        assert validate(x,y)
        with pytest.raises(ValueError):
            validate(x, numpy.where(y>0, 100., y))
        with pytest.raises(ValueError):
            validate(numpy.vstack((x,x[:1])),numpy.vstack((y,y[:1])))
    assert not numpy.array_equal(generate('train',19)[0],generate('validation',19)[0])


def test_synthetic_files_save_mask_and_disjoint_plans(tmp_path):
    from tools.hybrid.fresh.apertures import build

    result=build(tmp_path,dict(train=20,validation=8,shift=9))
    assert len(result)==3
    with numpy.load(tmp_path/'train.npz') as data:
        assert data['x'].shape[:2]==data['valid'].shape
        assert data['y'].shape[:2]==data['valid'].shape
        assert data['valid'].sum()==result['train']['windows']
        assert numpy.all(data['valid'].sum(1)>=2)


def fixture():
    torch = pytest.importorskip("torch")

    from tools.hybrid.fresh.apertures import generate, pad

    data = pad([generate('shift',3),generate('train',8)])
    return tuple(torch.from_numpy(data[k]) for k in ('x','y','valid'))


def test_conditional_sets_ignore_hidden_targets_and_padding_and_permute_with_windows():
    torch = pytest.importorskip("torch")

    from tools.hybrid.fresh.completion import Network, encode

    x,y,valid = fixture()
    hint = torch.tensor([1,0])
    known = torch.tensor([True,False])
    before = encode((x,y,valid),hint,known)
    y[0,2:] += 500
    y[1] += 800
    y[0,0] += 400
    assert torch.equal(before,encode((x,y,valid),hint,known))
    y[0,1] += .2
    assert not torch.equal(before,encode((x,y,valid),hint,known))
    order = torch.arange(x.size(1)).flip(0)
    padded = torch.cat((before,torch.full_like(before,3.)),dim=1)
    padding = torch.cat((valid,torch.zeros_like(valid)),dim=1)
    for model in ['linear','point','set']:
        net=Network(model)
        output=net(before,valid)
        assert torch.allclose(output[:,order],net(before[:,order],valid[:,order]),atol=1.e-6)
        assert torch.allclose(output,net(padded,padding)[:,:x.size(1)],atol=1.e-6)


def test_hint_and_padding_do_not_enter_the_loss():
    torch = pytest.importorskip("torch")

    from tools.hybrid.fresh.completion import excluded, loss

    x,y,valid = fixture()
    mask=excluded(valid,torch.tensor([0,2]))
    assert mask.sum()==valid.sum()-2
    changed=y.clone()
    changed[~mask]+=5
    assert loss(changed,y,mask)==0
    changed[0,1,1]+=1
    assert loss(changed,y,mask)>0


def test_generated_input_digest_is_checked(tmp_path):
    pytest.importorskip("torch")
    from tools.hybrid.fresh.apertures import build
    from tools.hybrid.fresh.completion import read

    info=build(tmp_path,dict(train=5))
    path=tmp_path/'train.npz'
    assert len(read(path,info['train']['sha256']))==3
    with pytest.raises(ValueError):
        read(path,'wrong')


def test_synthetic_score_refuses_whole_failed_row_and_skips_hint():
    torch = pytest.importorskip("torch")

    from tools.hybrid.fresh.aperture_scores import score

    x = torch.tensor([[[r,0,3,12,x,1] for r,x in [(0,2),(0,4),(1,3),(1,6)]]]).float()
    y = torch.tensor([[[.8,2.1]]*4])
    valid = torch.tensor([[True]*4])
    pred = y.clone()
    pred[0,1,1] = 4.
    out = score((x,y,valid),torch.tensor([2]),pred)
    assert out['kept']==1 and out['total']==3
    assert out['f75']==pytest.approx(.5)
    assert out['mae']==pytest.approx(1900/6,abs=.01)
    assert out['refused']==1
    assert score((x,y,valid),torch.tensor([1]),pred)['mae']==0.


def test_swapped_hint_never_changes_plan_or_targets():
    torch = pytest.importorskip("torch")

    from tools.hybrid.fresh.aperture_scores import shuffled

    x,y,v = fixture()
    before = y.clone()
    out = shuffled((x,y,v),torch.tensor([1,0]))
    assert torch.equal(out[0],x) and torch.equal(out[2],v)
    assert torch.equal(y,before) and torch.equal(out[1][1,0],y[0,1])
    assert torch.equal(out[1][0,0],y[0,0])


def test_inference_has_no_other_heights_and_preserves_every_gap():
    torch = pytest.importorskip("torch")

    from tools.hybrid.fresh.aperture_transfer import cases, predictions
    from tools.hybrid.fresh.completion import Network
    from tools.hybrid.fresh.twins import fixture, schemes

    rows=fixture(0)
    answers=list(schemes(rows).values())[0]
    changed=[list(v) for v in answers]
    changed[-1]=[.03,.22]
    batch,hint=cases(rows,answers)
    assert batch[1][0,1:].count_nonzero()==0
    assert batch[0].shape[0]==len(answers)
    nets=dict(set=Network('set'))
    first=predictions(nets,rows,answers)
    second=predictions(nets,rows,changed)
    for k in first:
        assert torch.equal(first[k][0],second[k][0])
        if k.endswith('_none'):
            assert torch.equal(first[k][0],first[k][-1])
    assert not torch.equal(first['copy'][-1],second['copy'][-1])


def test_failure_is_for_entire_row_even_when_second_window_is_valid():
    from tools.hybrid.fresh.aperture_transfer import apply

    row=dict(side='W',level=0,length=10,edge=3,peak=3,pitch=3,doors=[],
             windows=[dict(offset=x,width=1) for x in (1,3,5)])
    result=apply([row],[[.4,2.1],[-.2,2.1],[.8,2.1]],0)
    assert result[0]['boxes']==[] and result[0]['flags']==['vertical']
    assert [b['offset'] for b in result[0]['raw']]==[3,5]


def test_twins_bound_applies_to_maximum_for_each_queried_axis():
    pytest.importorskip("torch")
    from tools.hybrid.fresh.aperture_twins import verify

    answers = numpy.array([[[.6,2.1],[.5,2.]],[[.6,2.1],[1.5,2.]]])
    verify(answers,numpy.array([[250,0],[250,0]]))
    with pytest.raises(ValueError):
        verify(answers,numpy.array([[249,0],[249,0]]))


def test_vertical_projection_handles_inversion_boundaries_and_impossible_short_wall():
    torch = pytest.importorskip("torch")

    from tools.hybrid.fresh.aperture_limits import project

    inputs=torch.tensor([[-.1,2.1],[1.,2.8],[1.3,1.],[2.5,2.6],[.1,1.]])
    caps=torch.tensor([3.,2.4,3.,2.4,.15])
    result=project(inputs,caps)
    expected=torch.tensor([[0.,2.1],[1.,2.4],[1.,1.3],[2.1,2.4],[.1,1.]])
    assert torch.allclose(result,expected.double())
    assert torch.allclose(result,project(result,caps))


def test_local_height_copy_uses_inclusive_100mm_and_same_floor_or_row():
    torch = pytest.importorskip("torch")

    from tools.hybrid.fresh.aperture_limits import local

    x=torch.tensor([[[r,r//4,3.,9.,2.,w] for r,w in [(0,1.),(0,1.1),(1,1.),(1,1.2),(4,1.)]]])
    y=torch.tensor([[[.4,2.2]]*5])
    options=local((x,y,torch.ones(1,5,dtype=torch.bool)),torch.tensor([0]))
    assert torch.allclose(options['row'][0,:,0],torch.tensor([.4,.4,.9,.9,.9]))
    assert torch.allclose(options['floor'][0,:,0],torch.tensor([.4,.4,.4,.9,.9]))


def test_synthetic_exact_75_percent_is_inclusive_for_both_precisions():
    torch = pytest.importorskip("torch")
    from tools.hybrid.fresh import aperture_scores

    x=torch.tensor([[[0,0,3.,9.,2.,1.],[0,0,3.,9.,5.,1.]]])
    y=torch.tensor([[[1.20,2.25],[1.35,2.40]]])
    batch=x,y,torch.ones((1,2),dtype=torch.bool)
    copy=y[:,0:1].expand_as(y)
    for dtype in [torch.float32,torch.float64]:
        assert aperture_scores.score(batch,torch.tensor([0]),copy.to(dtype))['f75']==1
    short=copy.clone()
    short[:,1,1]-=.00001
    assert aperture_scores.score(batch,torch.tensor([0]),short)['f75']==0


def test_ablation_scrambles_only_heights_within_row_and_masks_only_network_width():
    torch = pytest.importorskip("torch")

    from tools.hybrid.fresh.width_train import alter

    x,y,v=fixture()
    y=torch.arange(y.numel()).reshape_as(y).float()
    a,b,c=alter((x,y,v),'permuted')
    assert torch.equal(a,x) and torch.equal(c,v) and not torch.equal(b,y)
    assert torch.equal(b[~v],y[~v])
    for i in [0,1]:
        for row in range(8):
            idx=v[i] & (x[i,:,0]==row)
            assert sorted(b[i,idx].tolist())==sorted(y[i,idx].tolist())
    a,b,c=alter((x,y,v),'masked')
    assert torch.equal(b,y) and torch.equal(c,v) and torch.equal(a[:,:,:5],x[:,:,:5])
    assert (a[:,:,5][v]==1.2).all() and (x[:,:,5][v]!=1.2).any()


def test_mask_width_at_inference_matches_training_and_leaves_features_unchanged():
    torch = pytest.importorskip("torch")

    from tools.hybrid.fresh.completion import Network, encode
    from tools.hybrid.fresh.width_scores import Masked
    from tools.hybrid.fresh.width_train import alter

    batch=fixture()
    hint=torch.tensor([1,0])
    model=Network('set').eval()
    for flag in [False,True]:
        known=torch.full((2,),flag)
        data=encode(batch,hint,known)
        old=data.clone()
        expected=encode(alter(batch,'masked'),hint,known)
        actual=Masked(model)(data,batch[2])
        assert torch.equal(actual,model(expected,batch[2]))
        assert not torch.equal(actual,model(data,batch[2]))
        assert torch.equal(data,old)


def test_learning_view_omits_sample_and_rejects_whole_row():
    pytest.importorskip("torch")
    from tools.hybrid.fresh.width_view import item

    windows=[dict(offset=x,width=1.) for x in (1.,3.,5.)]
    rows=[dict(windows=windows,level=0,length=6.,pitch=3.,edge=3.,peak=3.,doors=[])]
    groups=[[dict(w,id=i,sill=.5,height=2.) for i,w in enumerate(windows)]]
    scores,variants=item(rows,groups,[[9.,10.],[.5,2.5],[-.1,2.5]],0)
    assert scores['raw_n']==2 and scores['mae_mm']==pytest.approx(150)
    assert scores['n']==0 and not variants[0]['accepted']
    assert len(variants[0]['rejected'])==2
    scores,variants=item(rows,groups,[[9.,10.],[.5,2.5],[.5,2.5]],0)
    assert scores['mask75']['f1']==1 and scores['mae_mm']==0
    assert len(variants[0]['accepted'])==2 and not variants[0]['rejected']
