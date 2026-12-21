import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {build} from '../tools/hybrid/fresh/compare31/build.mjs';

const read=path=>readFileSync(path,'utf8');

test('Жребий скрывает оба метода, число домов проверяется до показа',t=>{
 const dir=mkdtempSync(join(tmpdir(),'compare31-'));
 t.after(()=>rmSync(dir,{recursive:true}));
 const file=join(dir,'experiment.json'),gallery=join(dir,'old.json'),catalog=join(dir,'catalog.json');
 const readOut=name=>read(join(dir,'compare',name));
 const house=i=>({version:'2.5',input:{i}});
 const five=start=>Array.from({length:5},(_,i)=>house(i+start));
 const methods={mmr:five(0),score:five(5),rules:five(10),random:five(15)};
 const rows=[{style:8,label:'Шале',methods}];
 const old=five(20).map(p=>({style:8,href:'../#gf25='+encodeURIComponent(JSON.stringify(p))}));
 writeFileSync(gallery,JSON.stringify(old));
 writeFileSync(catalog,'{}');
 const run=()=>{
  writeFileSync(file,JSON.stringify(rows));
  build(dir,gallery,catalog,(_,input)=>`<svg><g data-gf21="x"><rect width="${input.i}"/></g></svg>`);
 };
 run();
 const before=readOut('round-1.json');
 for(const [i,baseline] of ['3.0','score','random','rules'].entries()){
  const data=readOut(`round-${i+1}.json`);
  assert.doesNotMatch(data,/mmr|score|3\.0|rules|random|gf25|href|input/);
  const [trial]=JSON.parse(data);
  const key=JSON.parse(readOut(`key-${i+1}.json`));
  assert.deepEqual(key[trial.id].toSorted(),[baseline,'mmr'].toSorted());
  assert.equal(new Set(trial.sides.flat()).size,10);
  for(const image of trial.sides.flat())assert.doesNotMatch(readOut(image),/data-|title/);
 }
 run();
 assert.equal(before,readOut('round-1.json'));
 methods.score.pop();
 assert.throws(run,/5/);
});
