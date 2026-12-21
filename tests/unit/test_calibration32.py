"""Research-only gf#854. No external data required."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_window_transfer():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js required for the research studio")
    subprocess.run(  # noqa: S603 — fixed Node script, no user input
        [node, "--input-type=module"],
        cwd=ROOT,
        check=True,
        text=True,
        input="""
import assert from 'node:assert/strict';
import {reference32,compare32,measure32} from './tools/hybrid/fresh/calibration32.mjs';

const w={kind:'window',width:900,height:1200,sill:700,flags:[]};
const doc={family:'A',train:false,scope:'technical_only',unit:'mm',z:'above_local_floor',
 openings:[w,{...w,width:1100,height:null,sill:200,flags:['floor']},
 {...w,kind:'glazed_door',width:2000},{...w,rectangular:false,width:3000}]};
const a=reference32(doc,1,30);
assert.deepEqual(a.values,[1,1.2,.7]);
assert.deepEqual(a.counts,[2,1,1]);
assert.equal(a.density,1);
assert.deepEqual(a.joint,[.9*1.2,.9/1.2]);
const crossed=reference32({...doc,openings:[{...w,width:1000,height:2000},
 {...w,width:2000,height:1000}]},1,30);
assert.equal(crossed.joint[0],2);
for(const patch of [{train:true},{unit:'m'},{openings:[{...w,width:.9}]},
 {openings:[{...w,height:null}]},{openings:[{...w,flags:['width']}]}]){
 assert.throws(()=>reference32({...doc,...patch},1,30));
}
const h={c:{level:3},storeys:[{pts:[[0,0],[4,0],[4,3],[0,3]]}],
 walls:[{openings:[{kind:'entry',width:2,b:0,t:2},{kind:'window',width:1,b:3.75,t:5}]}]};
assert.deepEqual(measure32(h).values,[1,1.25,.75]);
assert.equal(measure32(h).density,10/14);
h.walls[0].openings[1].b=3-1e-12;
assert.equal(measure32(h).values[2],0);
const pool=[0,1,2,3,4,5].map(id=>({id,signature:String(id),score:id===5?.8:.9,
 project:{input:{plan:'bar',roof:'gable',floors:1}},density:1,joint:[1.08,.75],values:[id===0?2:1,1.2,.7]}));
const b={...a,family:'B'};
assert.throws(()=>compare32(pool,a,{...a}));
const {base,variant,lowerBound}=compare32(pool,a,b);
assert.deepEqual(base.ids,[0,1,2,3,4]);
assert.deepEqual(variant.ids,[1,2,3,4,5]);
assert.equal(variant.error,0);
assert.equal(lowerBound,0);
assert.deepEqual(base.ranges,[1,0,0]);
assert.ok(Math.abs(base.error-1/15)<1e-10);
assert.deepEqual(compare32(pool,a,{...b,values:[2,2,1]}).variant.ids,variant.ids);
pool[0].signature='1';
pool[5].project.input.floors=2;
assert.equal(compare32(pool,a,b).variant.missing,1);
assert.equal(compare32([],a,b).base.error,null);
""",
    )
