import test from 'node:test';
import assert from 'node:assert/strict';
import {decorate,dominant,configCheck,checkRelease} from '../tools/hybrid/fresh/corpus33/candidate.mjs';
import {plots} from '../tools/hybrid/fresh/synth/yard.mjs';

test('название материала учитывает сумму зон одного материала и открытую площадь',()=>{
 const zones=[{material:'wood',exposed:5},{material:'wood',exposed:6}];
 assert.equal(dominant('brick',{exposedMain:10,zones}),'wood');
 assert.equal(dominant('brick',{exposedMain:12,zones}),'brick');
 assert.throws(()=>dominant('brick',{exposedMain:0,zones:[]}));
});

test('соседние дома лежат за габаритом сада',()=>{
 for(const plot of plots.keys()){
  const body={input:{floors:1},yard:{plot,front:0}};
  const p=decorate(body,2,43);
  const [,,east,rear]=p.input.plot.bounds;
  assert.equal(p.input.neighbours.length,2);
  assert.ok(p.input.neighbours[0].bounds[1]>rear);
  assert.ok(p.input.neighbours[1].bounds[0]>east);
  assert.deepEqual(body.input,{floors:1});
 }
 assert.throws(()=>decorate({input:{floors:3}},0,42));
});

test('отказ при дефиците, повторе объёма или неподходящей этажности',()=>{
 const config={styles:[1],quota:1,seed:1,budget:4};
 configCheck(config);
 assert.throws(()=>configCheck({...config,styles:[1,1]}));
 const house={style:1,floors:1,signature:'a',id:'pa'};
 const other={...house,floors:2,signature:'b',id:'pb'};
 checkRelease([house,other],config);
 for(const rows of [[house],[house,{...other,signature:'a'}],[house,{...other,floors:3}],
  [house,{...other,style:2}],[house,{...other,floors:1}]])
  assert.throws(()=>checkRelease(rows,config));
});
