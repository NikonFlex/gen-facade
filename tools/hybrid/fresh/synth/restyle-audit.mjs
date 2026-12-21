import {generate} from './core.mjs';
import {restyle,styleDiff} from './restyle.mjs';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const lib=JSON.parse(readFileSync(process.argv[2],'utf8'));
const mats=Object.keys(lib.materials);
const snap=h=>h.walls.map(w=>w.openings);
const opCount=h=>h.walls.reduce((n,w)=>n+w.openings.length,0);
console.log('plan\tseed\tthemes\topenings\tmaterials\tunchanged\tnegative');
for(const plan of Object.keys(lib.plans)){
  for(let seed=0;seed<4;seed++){
    const h=generate(lib,{plan,seed,deck:'none',floors:2,grade:0,finish:'plain',casing:'plain'});
    const base=snap(h), oc=opCount(h), used=new Set();
    let unchanged=0, sample=null;
    for(let ti=0;ti<lib.themes.length;ti++){
      const id=mats[(seed*lib.themes.length+ti)%mats.length];
      const texture=((seed+ti)&1)===0;
      const finish=ti%2?'entry':'base';
      const after=generate(lib,restyle(h,{theme:ti,material:id,texture,finish}));
      assert.equal(styleDiff(h,after).ok,true,`${plan}/${seed}/${ti} styleDiff`);
      assert.deepStrictEqual(snap(after),base,`${plan}/${seed}/${ti} openings`);
      assert.equal(opCount(after),oc,`${plan}/${seed}/${ti} opening count`);
      assert.equal(after.c.theme,ti,`${plan}/${seed}/${ti} theme`);
      assert.equal(after.c.material,id,`${plan}/${seed}/${ti} material`);
      assert.equal(after.c.finish,finish,`${plan}/${seed}/${ti} finish`);
      assert.equal(after.c.texture,texture,`${plan}/${seed}/${ti} texture`);
      used.add(after.c.material);
      unchanged++;
      if(ti===0) sample=after;
    }
    const neg=structuredClone(sample);
    neg.walls[0].openings[0].u+=.01;
    assert.equal(styleDiff(h,neg).ok,false,`${plan}/${seed} negative control`);
    const detected=!styleDiff(h,neg).ok;
    console.log([plan,seed,lib.themes.length,oc,used.size,unchanged,detected].join('\t'));
  }
}
