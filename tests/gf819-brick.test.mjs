import test from 'node:test';
import assert from 'node:assert/strict';
import {assessBrick,selectHomes,tryPalette} from '../tools/hybrid/gf819/brick.mjs';

test('one trial per house with a weak window despite S=100',()=>{
 const row={id:'a',job:'brick',allowed:true,net:{s:100,minimum:0}};
 const cases=[row,{...row,allowed:false},{...row,id:'b',job:'wood'},
  {...row,id:'c',net:{s:100,minimum:null}},{...row,id:'d',net:{s:100,minimum:.25}},
  {...row,id:'e',net:{s:99,minimum:.1}},{...row,id:'f',net:{s:100,minimum:.249}}];
 assert.deepEqual(selectHomes(cases),['a','f']);
});

test('theme 33 is tried only when theme 7 fails the belt contrast guard',()=>{
 for(const delta of [.09,.10,.11]){
  const calls=[];
  const selected=tryPalette(theme=>{
   calls.push(theme);
   return {ok:theme===33||delta>=.1,beltDelta:theme===33?.14:delta};
  });
  assert.deepEqual(calls,delta<.1?[7,33]:[7]);
  assert.equal(selected.theme,delta<.1?33:7);
 }
});

function house(roof){
 const colors={main:'#7c352b',trim:'#f5f6f4',roof};
 const openings=['entry','window','window'].map(kind=>({kind}));
 const visible={area:20,main:12,borders:[{main:4,parts:[0]},{main:15,parts:[0]},
  {main:0,parts:[5]}]};
 const zones=[{color:roof}];
 return {walls:[{openings}],colors,c:{material:'brick'},
  metrics:{finishes:{walls:[{zones,visible}]}}};
}

test('brick keeps its own score and requires each window and the belt to contrast',()=>{
 const pass=assessBrick(house('#27292b'));
 assert.equal(pass.ok,true);
 assert.equal(pass.s,100);
 assert(pass.minimum>.25&&pass.beltDelta>.1);
 const weak=assessBrick(house('#f5f6f4'));
 assert(weak.contrast>.25&&weak.minimum===0);
 assert.equal(weak.ok,false);
 assert.match(weak.reason,/окн/);
 const disappeared=assessBrick(house('#7c352b'));
 assert.equal(disappeared.ok,false);
 assert.match(disappeared.reason,/пояс/);
 const hidden=house('#27292b');
 hidden.metrics.finishes.walls[0].visible.main=0;
 assert.equal(assessBrick(hidden).ok,false);
});
