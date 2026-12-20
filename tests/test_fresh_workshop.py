"""F17. Независимая сверка результатов редактора, без браузера и исходных документов."""

import pytest


def test_audit_catches_shift_and_missing_window():
    pytest.importorskip("torch")  # Проекция использует тензоры float64.
    from tools.hybrid.fresh.workshop_audit import verify_row

    gap=dict(width=1.2,offset=1.5)
    row=dict(length=10.,pitch=3.,edge=3.,peak=3.,windows=[gap],doors=[])
    w=dict(**gap,id='S1.1',trim='wide',low=.9,high=2.1,adjusted=False)
    options=dict(mode='given',rule='fixed',trim='wide')
    assert verify_row(row,[w],options,None)==(1,0,0)
    for wrong in [[],[dict(w,offset=1.51)],[dict(w,high=2.2)],[dict(w,trim='flat')]]:
        with pytest.raises(ValueError):
            verify_row(row,wrong,options,None)


def test_separated_files_for_editor_do_not_share_vertical_labels(tmp_path):
    import json

    from tools.hybrid.fresh.workshop_inputs import export

    row=dict(side='S',level=0,length=9.,pitch=3.,edge=3.,peak=3.,windows=[],doors=[])
    path=tmp_path/'blind.json'
    path.write_text(json.dumps([row]))
    target=tmp_path/'output.json'
    export(path,target)
    assert json.loads(target.read_text())==[row]
    row['windows']=[dict(offset=1.5,width=1.2)]
    path.write_text(json.dumps([row]))
    with pytest.raises(ValueError):
        export(path,target)
    row['windows'][0]['sill']=1.
    path=tmp_path/'given.json'
    path.write_text(json.dumps([row]))
    with pytest.raises(ValueError):
        export(path,target)
