// One hex digit per fixture. Bit 0 = smaller ID, bit 1 = larger ID.
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {geometryOnly,Constraint} from './synth/core.mjs';
import {example21} from './synth/examples21.mjs';

const library=JSON.parse(readFileSync(new URL('./synth/library.json',import.meta.url)));
export function mask(rows,a,b){
 function applied(id){
  const found=rows.filter(r=>r.id===id);
  if(!found.length||found.some(r=>r.status!=='applied'&&(r.status!=='skip'||!r.reason)))
   throw Error('Нет результата или причины для '+id);
  return found.some(r=>r.status==='applied');
 }
 const placed=Number(applied(a))+2*Number(applied(b));
 const walls=id=>rows.filter(r=>r.id===id&&r.status==='applied'&&Number.isInteger(r.wall)).map(r=>r.wall);
 const first=new Set(walls(a));
 const same=walls(b).some(w=>first.has(w));
 const clash=rows.some(r=>r.status==='skip'&&r.reason?.startsWith('Пересечение с gf21-'));
 return placed+(same?4:0)+(clash?8:0);
}
export function pairTrial(a,b,k){
 const input=k===0?example21(a):k===1?{...example21(b),seed:824}:
  {plan:'bar',width:14,depth:10,deck:'terrace',span:5,floors:2,seed:838};
 input.decor={items:k===1?[b,a]:[a,b],density:4};
 return mask(geometryOnly(library,input).decor.log,a,b);
}
export function control(id){
 try{geometryOnly(library,{decor:{required:[id],forbid:[id]}})}
 catch(e){
  if(e instanceof Constraint&&e.message.includes('обязательна и запрещена'))return true;
  throw e;
 }
 throw Error('Принят конфликт '+id);
}
const entry=process.argv[1];
if(entry&&import.meta.url===pathToFileURL(entry).href){
 const [first=1,stride=1]=process.argv.slice(2).map(Number);
 if(![first,stride].every(Number.isSafeInteger)||first<1||stride<first)throw Error('Номер части и шаг');
 for(let a=first;a<=182;a+=stride){
  if(a<=41)control(a);
  const row=[a];
  for(let b=a+1;b<=183;b++)row.push([0,1,2].map(k=>pairTrial(a,b,k).toString(16)).join(''));
  console.log(row.join('\t'));
 }
}
