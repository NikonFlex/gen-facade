import {test,assert} from './gf21-fixtures.mjs';
import {readFileSync} from 'node:fs';
import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
import {garden25,restore25,link25} from '../tools/hybrid/fresh/synth/project25.mjs';

const dir=process.env.GF24;
function check(lib,cards,name){
 const text=readFileSync(new URL('./fixtures/gf29/'+name+'.json',import.meta.url),'utf8');
 const project=restore25(cards,text),{input,yard}=project;
 assert.deepEqual(restore25(cards,link25(project)),project);
 const card=cards.find(c=>c.id===yard.house),h=generate(lib,input);
 const {rows,index}=garden25(h,yard,card);
 assert.ok(rows.some(r=>r.sun<r.sunWithoutNeighbours),name);
 assert.equal(rows[index].sun,Math.max(...rows.map(r=>r.sun)));
 assert.ok(h.metrics.neighbours.windows.some(w=>w.room==='Гостиная'&&w.first?.id==='B'));
 return {h,card};
}
test('Проекты студии 2.5 — 24 профиля × 5 уровней и уступ 2.6',{skip:!dir},()=>{
 const read=name=>JSON.parse(readFileSync(dir+'/'+name+'.json'));
 const lib=read('catalog'),{cards}=read('houses');
 for(let style=1;style<=24;style++){
  const counts=[];
  for(let density=0;density<=4;density++){
   const {h,card}=check(lib,cards,style+'-'+density);
   assert.equal(card.style,style);
   assert.deepEqual(h.c.decor,{...card.input.decor,density});
   counts.push(new Set(h.decor.log.filter(r=>r.status==='applied').map(r=>r.id)).size);
  }
  console.log(style,counts);
  assert.equal(counts[0],0);
  assert.ok(counts[4]>0);
 }
 assert.equal(check(lib,cards,'upper').h.interface26.overhang,18);
});
