import assert from 'node:assert/strict';
import {geometryOnly} from './core.mjs';
import {compareWingLinks} from './wing-links.mjs';
import lib from './library.json' with {type:'json'};

console.log('wall\tfloor\tcase\tpassages\twidth\tchange');
for(const wall of [1,2,3])for(const floor of [1,2]){
 const c={plan:'bar',width:12,depth:10,deck:'none',grade:0,floors:3,roof:'flat',
  wings:[{wall,from:1,to:8,depth:3,floors:2,roof:'flat',rise:0}]};
 const fixed=geometryOnly(lib,c).walls.map(w=>w.openings);
 const build=doors=>geometryOnly(lib,{...c,fixed,sightlines:{floor,tolerance:.1,
  partitions:doors?[]:null,...(doors?{joins:[{wall,doors}]}:{})}});
 const base=build(lib.joinExamples.one);
 for(const [key,doors] of Object.entries({unknown:null,...lib.joinExamples})){
  const h=build(doors);
  assert.deepEqual(h.walls.map(w=>w.openings),fixed);
  const changes=compareWingLinks(base,h);
  const expected=({unknown:null,closed:0,raised:0,low:0,one:1,two:2})[key];
  const f=h.metrics.wingLinks.floors[floor-1],change=changes.floors.find(v=>v.floor===floor);
  assert.equal(f.count,expected);
  assert.equal(f.totalWidth,expected);
  assert.equal(change.delta,expected===null?null:expected-1);
  assert.equal(h.metrics.wingLinks.floors[2-floor].count,null);
  console.log([wall,floor,key,expected??'-',f.totalWidth??'-',change.delta??'-'].join('\t'));
 }
}
