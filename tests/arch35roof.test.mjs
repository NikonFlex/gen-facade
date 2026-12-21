import test from 'node:test';
import assert from 'node:assert/strict';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import {geometryOnly,roofAt} from '../tools/hybrid/fresh/synth/core.mjs';
import {blockHit} from '../tools/hybrid/fresh/synth/shade.mjs';
import {lightGeometry} from '../tools/hybrid/fresh/arch34/light.mjs';
import {roofInput,roofReport,roofChoices,roofSvg} from '../tools/hybrid/fresh/arch35/roof.mjs';

const base={plan:'bar',width:11,depth:12,grade:0,texture:false,deck:'none',decor:{items:[9,122,124]}};
const sample=(style,patch={})=>geometryOnly(lib,roofInput({...base,...patch},style,35100));

test('3.5 · перекрёстные щипцы и полувальма присутствуют в геометрии, чертеже и лучах',()=>{
 for(const [style,form] of [[9,'half'],[18,'cross']]){
  const h=sample(style);
  assert.equal(h.roofForm.kind,form);
  assert.equal(h.planes.length,4);
  const report=roofReport(h);
  assert.ok(roofSvg(h).includes(report.label));
  for(const [x,y] of [[.25,6],[5.5,.25],[2,4]]){
   const z=roofAt(h,x,y);
   assert.equal(blockHit(lightGeometry(h),[x,z-.01,-y],[0,1,0]),true);
   assert.equal(blockHit(lightGeometry(h),[x,z+.01,-y],[0,1,0]),false);
  }
 }
 assert.deepEqual(base.decor.items,[9,122,124]);
});

test('3.5 · вырез двора исключает общий фронтон, пролёт составной вальмы измерен по скату',()=>{
 for(const plan of ['wing','court']){
  const input={...base,plan,width:14,depth:10};
  for(let id=1;id<=24;id++)assert.ok(roofChoices(input,id).every(r=>r.roof!=='gable'));
  const h=sample(20,input);
  assert.equal(h.roofForm.kind,'compound');
  assert.ok(roofReport(h).valleys>0);
  assert.ok(roofReport(h).angles.every(v=>Math.abs(v-15)<.03));
  assert.throws(()=>roofReport({...h,c:{...h.c,roof:'gable'}}),/конёк/);
 }
});

test('3.5 · изменение пролёта влияет на выбор, сохранены асимметрия и запреты',()=>{
 assert.notEqual(sample(3,{depth:9}).c.roof,sample(3,{depth:18}).c.roof);
 assert.notEqual(sample(10).c.ridgeAt,.5);
 assert.notEqual(sample(9,{decor:{items:[],forbid:[123]}}).c.gableForm,'half');
 assert.notEqual(sample(4,{depth:8}).c.roof,'gable');
});
