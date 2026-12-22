// Post-hoc diagnostic. The original measurements and picks stay in gallery.json.
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {save} from '../gf82/run.mjs';
import {read,lib} from '../gf88/scan.mjs';
import {root} from './scan.mjs';

export function check(v,base,changed){
 return v.s===100&&v.minimum!==null&&v.minimum>=.25&&(base.s===100||changed);
}

export function repair(row,images,belt){
 const {net,base,direct,allowed}=row;
 const usable=v=>(allowed||!v.reduce)&&v.a>=net.a&&check(v,base,images[v.image]!==images[base.image]);
 if(usable(net))return {...net,source:'net'};
 if(usable(direct))return {...direct,source:'direct',reason:'Помогла первая палитра с контрастными рамами.'};
 if(belt&&usable(belt))return {...belt,source:'belt'};
 return {...net,source:'hold',reason:net.reason||'Не удалось подтвердить результат на чертеже.'};
}

function candidate(c,images,probe){
 if(!probe?.ok||probe.s!==100)return null;
 const image=c.id+'-'+c.job+'-belt';
 const theme=probe.theme??(c.job==='wood'?17:7);
 assert(probe.beltDelta>=.10&&probe.minimum>=.25&&probe.share>=.50);
 assert.notEqual(probe.images[0],probe.images[1]);
 images[image]=probe.images[1];
 return {image,theme:lib.themes[theme].name,material:c.direct.material,reduce:false,
  s:probe.s,a:probe.a,share:probe.share,minimum:probe.minimum,contrast:probe.contrast,
  reason:'Пояс окрашен в цвет крыши. Его материал и высота сохранены.'};
}
function summary(cases,by){
 const count=fn=>cases.filter(fn).length;
 return {total:cases.length,verified:count(c=>c[by].source!=='hold'),
  original:count(c=>c[by].source==='net'),palette:count(c=>c[by].source==='direct'),
  belt:count(c=>c[by].source==='belt'),unresolved:count(c=>c[by].source==='hold')};
}
export function explain(c,doc){
 if(c.allowed||!doc.belt||doc.base.f.mainShare>0)return;
 const why='Пояс закрывает всю стену. Чтобы открыть основное покрытие, нужно разрешить сужение пояса.';
 for(const name of ['direct','net','rule','oracle','checked','byRule']){
  if(c[name]&&c[name].s!==100)c[name].reason=why;
 }
}

function run(){
 const data=read(root+'gallery.json'),images=data.images;
 const probes={wood:read(root+'belt-test.json').cases,brick:read(root+'brick.json').cases};
 const pixels=read(root+'pixels.json').cases;
 assert.equal(pixels.length,data.cases.length);
 for(const [i,c] of data.cases.entries()){
  const p=pixels[i];
  for(const field of ['id','job','allowed'])assert.equal(p[field],c[field]);
  const alt=candidate(c,images,probes[c.job]?.find(x=>x.id===c.id));
  for(const name of ['direct','net','rule','oracle']){
   const v=c[name];
   if(v.s>c.base.s&&images[v.image]===images[c.base.image])
    v.reason='Материал изменился в проекте, но чертёж выглядит так же.';
  }
  c.checked=repair(c,images,alt);
  c.byRule=repair({...c,net:c.rule},images,alt);
  if(c.checked.source==='hold')explain(c,read(root+'test/'+c.id+'.json'));
  assert.equal(c.checked.source==='net',check(c.net,c.base,p.base.pixels>0));
 }
 data.review={net:summary(data.cases,'checked'),rule:summary(data.cases,'byRule')};
 save(root+'reviewed.json',data);
 console.log(data.review);
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)run();
