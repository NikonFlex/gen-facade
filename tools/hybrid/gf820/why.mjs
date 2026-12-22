import {catalog21} from '../fresh/synth/registry21.mjs';
import {build} from '../fresh/synth/trim21.mjs';

const names=new Map(catalog21.map(([id,,,label])=>[id,label]));
const generic='Нет подходящего места или основания';

function collision(reason){
 const match=/^Пересечение с gf21-(\d+)-(\d+)-\d+$/.exec(reason);
 if(!match||!names.has(+match[1]))return reason;
 return 'Пересечение с деталью «'+names.get(+match[1])+'» на стене '+(+match[2]+1);
}

// Keep every opening and its footprint. Mask only the other requests for decor.
function single(h,w,code,opts){
 if(w.openings.filter(o=>o.kind==='window').length<2)return false;
 return w.openings.some((o,i)=>{
  if(o.kind!=='window')return false;
  const openings=w.openings.map((p,j)=>j===i||p.kind!=='window'?p:{...p,shape:'arch'});
  return build(h,{...w,openings},code,opts).length>0;
 });
}

export function why(h,wall,code,scale,reason){
 if(reason!==generic)return collision(reason);
 const w=h.walls[wall];
 if(!w||![39,40,45,47,54].includes(code))return reason;
 // decor21 supplies casing support to crowns and shutters, never to planters.
 const support=code===54?[]:h.decor.parts.filter(p=>p.wall===wall&&[37,38].includes(p.id));
 const opts={scale,support};
 const fits=changes=>build({...h,...changes},w,code,opts).length>0;
 if(fits({}))return reason;
 const evidence=[];
 if(h.platforms?.length&&fits({platforms:[]}))evidence.push('Зону детали занимает конструкция площадки');
 if(h.screens?.length&&fits({screens:[]}))evidence.push('Зону детали занимает экран');
 for(const other of h.walls){
  if(other.index!==wall&&fits({walls:h.walls.filter(p=>p!==other)}))
   evidence.push('Недостаточно места у стены '+(other.index+1)+' с учётом выступов');
 }
 if(support.length&&build(h,w,code,{scale}).length)
  evidence.push('Без учёта габаритов наличника деталь помещается');
 if(single(h,w,code,opts))evidence.push('При совместной установке детали окон пересекаются друг с другом');
 return evidence.length===1?evidence[0]:reason;
}
