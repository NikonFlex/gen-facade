// Run explicitly with the two read-only files used by check24.mjs.
import test from 'node:test';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
import {alternatives,entrance,plots,styles,validate} from '../tools/hybrid/fresh/synth/yard.mjs';

const dir=process.env.GF24;
const read=name=>JSON.parse(readFileSync(dir+'/'+name+'.json'));
test('Серия 2.4 и размеры профиля 8',{skip:!dir},()=>{
 const lib=read('catalog'),{cards}=read('houses');
 checkSeries(lib,cards);
 checkSizes(lib,cards);
});
function checkSeries(lib,cards){
 const inputs=new Map(),geometries=new Set();
 for(const {input:c} of cards){
  const terrace=['terrace','both'].includes(c.deck);
  const key=[c.width,c.depth,c.entryAt,c.base,terrace?c.span:2,terrace?c.projection:1].join();
  if(!inputs.has(key))inputs.set(key,c);
 }
 let conditions=0,layouts=0;
 function check(h,i,sign){
  const rows=alternatives(plots[i%plots.length],styles[i%styles.length],sign,h);
  assert.ok(rows.length);
  for(const plan of rows){
   validate(plan);
   layouts++;
  }
  conditions++;
 }
 for(const [i,input] of [...inputs.values()].entries()){
  const h=generate(lib,input);
  geometries.add(JSON.stringify(entrance(h)));
  for(const sign of [-1,0,1])check(h,i,sign);
 }
 assert.equal(geometries.size,27);
 console.log({cards:cards.length,geometries:geometries.size,conditions,layouts});

}

// First dimensional proposal for each of the five profile 8 slots in build30.
function checkSizes(lib,cards){
 for(const [i,plan] of ['bay','cut','bar','wing','court'].entries()){
  const n=40+i,floors=1+i%2;
  const {input}=cards.find(c=>c.style===8&&!c.locked&&c.input.plan===plan&&c.input.floors===floors);
  const width=9+n*7%10*.5,depth=6+n*3%7*.5;
  const h=generate(lib,{...input,width,depth,seed:1000*n,span:Math.min(input.span,4.5)});
  const rows=alternatives(plots[n%10],styles[(n+8)%7],[0,1,-1][n%3],h);
  assert.ok(rows.length);
  for(const row of rows)validate(row);
  console.log({plan,width,depth,layouts:rows.length});
 }
}
