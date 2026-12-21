import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync,copyFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {generate,elevation21} from './synth/core.mjs';
import {checkWindows,diff,target,align} from './roof-measure.mjs';

const [catalog,choice,out]=process.argv.slice(2);
if(!out)throw Error('roof-study.mjs catalog.json choice/audit.json output');
const read=name=>JSON.parse(readFileSync(name));
const write=(name,data)=>writeFileSync(out+'/'+name,data);
const hash=data=>createHash('sha256').update(data).digest('hex');
const digest=obj=>hash(JSON.stringify(obj));
const lib=read(catalog),audit=read(choice);
mkdirSync(out,{recursive:true});
copyFileSync(new URL('roof-study.html',import.meta.url),out+'/index.html');
const saved=new Set();
function save(svg){
  const name=hash(svg)+'.svg';
  if(!saved.has(name))write(name,svg);
  saved.add(name);
  return name;
}
const profiles=audit.sources.map(({id,label,items},i)=>{
  assert.equal(+id,i+1);
  const ids=items.split(',').map(Number);
  assert.deepEqual(ids,audit.houses[0].profiles[i].items);
  return {id:+id,label,items:ids};
});
assert.equal(profiles.length,24);
function bar(width,depth,floors,rise){
  const fixed=[width,depth,width,depth].map(len=>Array.from({length:floors},(_,i)=>
    [.25,.75].map(x=>({kind:'window',u:x*len,width:1.4,b:i*3.2+.8,t:i*3.2+2.3,panes:2}))).flat());
  fixed[0].splice(1,0,{kind:'entry',u:width/2,width:1.22,b:0,t:2.42,panes:1});
  return {plan:'bar',width,depth,floors,rise,grade:0,deck:'none',fixed};
}
const houses={A:audit.houses[0].input,B:bar(10,6,1,2),C:bar(18,10,3,3.8)};
const omitRoof=({roof,...rest})=>rest;
const uniq=a=>[...new Set(a)];
function run(input){
  const clone=structuredClone(input);
  const h=generate(lib,clone);
  assert.deepEqual(clone,input);
  const {width:w,depth:d,fixed,roof,decor}=input;
  assert.deepEqual(h.pts,[[0,0],[w,0],[w,d],[0,d]]);
  assert.equal(h.c.roof,roof);
  assert.deepEqual(h.c.fixed,fixed);
  const openings=h.walls.map(w=>w.openings);
  checkWindows(fixed,openings);

  const {log,parts,rooftop,effects}=h.decor;
  assert.deepEqual(uniq(log.map(r=>r.id)).sort(),[...decor.items].sort());
  assert.equal(uniq(log.map(target)).length,log.length);
  for(const id of decor.items){
    const walls=log.filter(r=>r.id===id).map(r=>r.wall);
    assert.deepEqual(walls,walls[0]===null?[null]:[0,1,2,3]);
  }
  for(const r of log){
    assert(['skip','applied'].includes(r.status));
    assert.equal(r.status==='skip',r.count===0);
  }
  const ok=log.filter(r=>r.status==='applied');
  const ids=uniq(ok.map(r=>r.id));
  return {views:h.walls.map(w=>elevation21(h,w)),decks:h.decks,tops:h.walls.map(w=>w.top),planes:h.planes,settings:digest(omitRoof(h.c)),windows:digest(openings),log,ids,
    missing:decor.items.filter(id=>!ids.includes(id)),geometry:parts.length+(rooftop?.solids.length??0),
    effects:Object.keys(effects)};
}
const data=[];
for(const density of [4,0,1,2,3])for(const [house,base] of Object.entries(houses))
for(const {id,items} of profiles){
  const decor=density===4?{items}:{items,density};
  const a={...base,decor,roof:'gable'},b={...base,decor,roof:'flat'};
  assert.deepEqual(omitRoof(a),omitRoof(b));
  const g=run(a),f=run(b);
  assert.equal(g.settings,f.settings);
  assert.equal(g.windows,f.windows);
  assert.deepEqual(g.log.map(target),f.log.map(target));
  const delta=diff(g.log,f.log);
  for(let i=0;i<4;i++){
    const pair=align([g.views[i],f.views[i]]);
    g.views[i]=save(pair[0]);
    f.views[i]=save(pair[1]);
  }
  data.push({density,house,id,g,f,delta});
}
const hashes=[catalog,choice].map(path=>hash(readFileSync(path)));
write('runs.json',JSON.stringify({hashes,houses,profiles,data,names:audit.names,sources:audit.sources}));
console.log(data.length,'pairs',saved.size,'drawings');
