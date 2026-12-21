import * as rooftop from './rooftop21.mjs';
import * as links from './links21.mjs';
import * as apertures from './aperture21.mjs';
import {applyEffect,effects21,lamp21,validateAppearance} from './appearance21.mjs';
// The input describes intent. Only the resolved, wall-local prisms are drawn.
import {builders,catalog21} from './registry21.mjs';
import {requireRule as check} from './rules.mjs';
const catalog=new Map(catalog21.map(([id,family,priority,label])=>[id,{family,priority,label}]));
const families=new Set(catalog21.map(row=>row[1]));
export const available21=catalog21.filter(([id,f])=>effects21.includes(id)||rooftop.ids.includes(id)||links.ids.includes(id)||apertures.ids.includes(id)||builders[f]?.ids.includes(id)).map(row=>row[0]);
const paintKeys=['scale','color','material','wall','floor','opening'];
const hex=v=>typeof v==='string'&&/^#[a-f0-9]{6}$/i.test(v);
const object=v=>v!==null&&typeof v==='object'&&!Array.isArray(v);
const exists=(v,k)=>Object.hasOwn(v,k);
const level=n=>Number.isInteger(n)&&n>=0&&n<=4;
const paints={zinc:[.5,.7],copper:[.4,.85],wood:[.75,.65],stone:[.96,.87],metal:[.38,.26],glass:[.14,.08],plaster:[1,0]};
function keys(data,fields){
 check(object(data),'Ожидается объект оформления');
 for(const k of Object.keys(data))check(fields.includes(k),'Неизвестный параметр оформления '+k);
}
function options(h,o){
 if(exists(o,'color'))check(hex(o.color),'Цвет детали в формате #RRGGBB');
 if(exists(o,'material'))check(typeof o.material==='string'&&exists(paints,o.material),'Неизвестный материал детали');
 if(exists(o,'scale'))check(Number.isFinite(o.scale)&&o.scale>=.75&&o.scale<=1.25,'Масштаб от 0.75 до 1.25');
 if(exists(o,'wall'))check(Number.isInteger(o.wall)&&h.walls[o.wall],'Нет такой стены');
 if(exists(o,'floor'))check(Number.isInteger(o.floor)&&o.floor>=1&&o.floor<=h.c.floors,'Нет такого этажа');
 if(exists(o,'opening'))check(Number.isInteger(o.opening)&&h.walls[o.wall]?.openings[o.opening],'Для проёма нужны стена и номер');
}
function validate(h,d){
 keys(d,[...paintKeys,'hearth','items','required','forbid','families','density','overrides','locks','intensity','kelvin','roofPattern']);
 options(h,d);validateAppearance(d);
 if(exists(d,'density'))check(level(d.density),'Насыщенность от 0 до 4');
 for(const k of ['items','required','forbid']){
  if(!exists(d,k))continue;
  const ids=d[k];
  check(Array.isArray(ids)&&ids.every(id=>catalog.has(id))&&new Set(ids).size===ids.length,'Проверьте номера деталей '+k);
 }
 if(exists(d,'families')){
  keys(d.families,[...families]);
  for(const n of Object.values(d.families))check(level(n),'Насыщенность семейства от 0 до 4');
 }
 if(exists(d,'overrides')){
  keys(d.overrides,[...catalog.keys()].map(String));
  for(const o of Object.values(d.overrides)){
   keys(o,paintKeys);
   options(h,{...d,...o});
  }
 }
}
function snapshot(h,id,parts){
 return JSON.stringify(parts.filter(p=>p.id===id).map(p=>{
  const w=h.walls[p.wall];
  return [w.start,w.end,p];
 }));
}
export function pin21(h,id){
 const d=h.c.decor;
 check(h.decor?.rooftop?.id===id||h.decor?.parts.some(p=>p.id===id),'Сначала разместите деталь '+id);
 const previous=d.locks??[];
 if(previous.some(x=>x.id===id))return previous;
 const opts=settings(d,id);
 if(d.hearth&&[114,115].includes(id))opts.wall=d.hearth.wall;
 for(const k of ['material','color'])if(opts[k]===null)delete opts[k];
 const roof=h.decor.rooftop?.id===id?h.decor.rooftop:null;
 const colors=roof?roof.solids.map(p=>p.color):h.decor.parts.filter(p=>p.id===id).map(p=>p.color);
 const state=roof?JSON.stringify(roof):snapshot(h,id,h.decor.parts);
 return [...previous,{id,opts,colors,snapshot:state}];
}
// A synthetic hearth is a design input, never inferred from an available pier.
function connectHearth(h,d,pins){
 check(object(d.hearth),'Проверьте параметры очага');
 keys(d.hearth,['wall','u']);
 const {wall,u}=d.hearth;
 check(Number.isInteger(wall)&&h.walls[wall]&&Number.isFinite(u),'Проверьте стену и ось очага');
 const overrides={...d.overrides};
 for(const id of [114,115]){
  const o=pins.get(id)??settings(d,id);
  check((pins.has(id)?o.wall:o.wall??wall)===wall&&o.scale===1,'Стена и масштаб трубы заданы очагом');
  overrides[id]={...overrides[id],wall};
 }
 return {...d,overrides,required:[...d.required??[],114,115]};
}
function normalize(h,d){
 validate(h,d);
 const {items=[],forbid=[],locks=[]}=d;
 check(Array.isArray(locks)&&locks.length<=catalog.size,'Проверьте фиксации');
 const pins=new Map();
 for(const lock of locks){
  keys(lock,['id','opts','snapshot','colors']);
  check(Array.isArray(lock.colors)&&lock.colors.every(hex),'Палитра фиксации');
  check(catalog.has(lock.id)&&!pins.has(lock.id)&&typeof lock.snapshot==='string','Некорректная фиксация');
  keys(lock.opts,paintKeys);
  options(h,lock.opts);
  pins.set(lock.id,lock.opts);
 }
 if(exists(d,'hearth'))d=connectHearth(h,d,pins);
 const required=[...new Set([...pins.keys(),...d.required??[]])];
 for(const id of required){
  check(!forbid.includes(id),'Деталь '+id+' обязательна и запрещена');
  check(d.families?.[catalog.get(id).family]!==0,'Выключено семейство обязательной детали '+id);
 }
 const rest=items.filter(id=>!required.includes(id));
 return {ids:[...ordered(required),...ordered(rest)],d:{...d,required},pins};
}
// A handle, shutter or crown is dimensioned against its support, if requested.
const trimAttachments=[39,40,41,45,46,47,48,56,57,58];
function ordered(ids){
 const dependents=ids.some(id=>id===37||id===38)?[...trimAttachments,68]:[39,40,41,45,46,47,48,68];
 return ids.slice().sort((a,b)=>Number(dependents.includes(a))-Number(dependents.includes(b)));
}
function threshold(seed,id){
 // Independent of the proposal stream and of the order of unrelated controls.
 const a=Math.imul(seed+1,0x85ebca6b)^Math.imul(id,0x9e3779b1);
 return 1+((a^(a>>>16))&3);
}
function skipReason(h,id,d){
 const {family}=catalog.get(id);
 if(d.forbid?.includes(id))return 'Явный запрет';
 if(!available21.includes(id))return 'Геометрия не реализована';
 if(d.required?.includes(id))return '';
 const n=d.families?.[family]??d.density??4;
 return n<threshold(h.c.seed,id)?'Уровень насыщенности':'';
}
// Resolve structural changes before constructing wall tops. The original options
// stay intact, so removing decor restores the previous roof without a second input.
export function roofVariant21(c){
 if(c.gableForm==='half')return 123;
 if(c.roof!=='gable'||c.ridgeLock||c.roofView||c.lightGoal||c.wings?.length||c.rise<=0)return null;
 const d=c.decor;
 if(!object(d))return null;
 const requests=[d.required,d.items].filter(Array.isArray).flat();
 for(const id of requests){
  if(id!==122&&id!==123)continue;
  if(![d.forbid,d.required].every(v=>v===undefined||Array.isArray(v)))return null;
  if(skipReason({c},id,d))continue;
  if(id===123&&(c.fold||c.points||c.bay||c.recess||c.plan!=='bar'))continue;
  return id;
 }
 return null;
}
export function specialPlanes21(c,height,planes){
 if(roofVariant21(c)!==123)return planes;
 const slope=.45*c.rise/(.18*c.depth),edge=height+.55*c.rise;
 return [...planes,[0,slope,edge],[0,-slope,edge+c.depth*slope]];
}
function settings(d,id){
 const o={scale:1,color:null,material:null};
 for(const k of paintKeys)if(exists(d,k))o[k]=d[k];
 return Object.assign(o,d.overrides?.[id]);
}
function allowed(h,p,o){
 if(o.opening!==undefined&&p.opening!==o.opening)return false;
 if(o.floor===undefined)return true;
 const opening=h.walls[p.wall].openings[p.opening];
 const [low,high]=range(p.points.map(q=>q[1]));
 if(opening===undefined&&high-low>h.c.level+1e-8)return false;
 if(p.id===10)return Math.round((low+high)/(2*h.c.level))+1===o.floor;
 const y=opening?.b??(low+high)/2;
 return Math.floor(y/h.c.level)+1===o.floor;
}
function part(raw,w,id,index){
 const {points,z,depth,color,opening}=raw;
 check(Array.isArray(points)&&points.length>=3&&points.every(p=>Array.isArray(p)&&p.length===2&&p.every(Number.isFinite)),
  'Некорректный контур детали '+id);
 check(Number.isFinite(z)&&(id===21?z<0&&z+depth<1e-8:id===175?z>=-5.8:z>=0)&&Number.isFinite(depth)&&depth>0&&hex(color),'Некорректная призма детали '+id);
 check(opening===undefined||Number.isInteger(opening)&&w.openings[opening],'Нет привязки детали '+id);
 return {...raw,id,key:'gf21-'+id+'-'+w.index+'-'+index,wall:w.index};
}
function supports(ctx,w,id){
 if(id===68)return ctx.parts.filter(p=>p.wall===w.index&&p.id>=59&&p.id<=67);
 if(trimAttachments.includes(id))return ctx.parts.filter(p=>p.wall===w.index&&[37,38].includes(p.id));
 return [];
}
function belowEaves(w){
 const slopes=w.top.slice(1).map(([x,y],i)=>{
  const [u,t]=w.top[i];
  return x-u>1e-8?Math.hypot(1,(y-t)/(x-u)):1;
 });
 const inset=.07*Math.max(1,...slopes);
 return {...w,inset,top:w.top.map(([u,y])=>[u,y-inset])};
}
function generateParts(ctx,w,id,o){
 const {h}=ctx;
 const support=supports(ctx,w,id);
 if(catalog.get(id).family==='wall')w=belowEaves(w);
 const family=apertures.ids.includes(id)?apertures:builders[catalog.get(id).family];
 const parts=family.build(h,w,id,{...o,support}).map((raw,i)=>part(raw,w,id,i));
 const selected=parts.filter(p=>allowed(h,p,o));
 for(const p of selected){
  if(id===68&&support.length)p.z+=Math.max(...support.map(a=>a.z+a.depth));
  if(o.color&&!p.lens&&!p.glass&&catalog.get(id).family==='wall')p.color=o.color;
  if(o.material)p.material=o.material;
 }
 return selected;
}
export function localPoint21(w,u,y,z){
 const [x,b]=w.start,dx=(w.end[0]-x)/w.length,db=(w.end[1]-b)/w.length;
 return [x+u*dx+z*db,y,-b-u*db+z*dx];
}
const range=xs=>[Math.min(...xs),Math.max(...xs)];
export function envelope(w,p){
 const [a,b]=range(p.points.map(q=>q[0]));
 const rect=[a,b].flatMap(u=>[p.z,p.z+p.depth].map(z=>localPoint21(w,u,0,z)));
 const [x,,v]=rect[0],[r,,s]=rect[1],[t,,q]=rect[2];
 return {rect,x:range(rect.map(v=>v[0])),z:range(rect.map(v=>v[2])),y:range(p.points.map(q=>q[1])),axes:[[r-x,s-v],[t-x,q-v]]};
}
const overlap=([a,b],[c,d])=>Math.min(b,d)-Math.max(a,c)>1e-7;
export function intersects(a,b){
 if(a.x[1]<=b.x[0]||b.x[1]<=a.x[0]||a.z[1]<=b.z[0]||b.z[1]<=a.z[0])return false;
 if(!overlap(a.y,b.y))return false;
 for(const [x,z] of [...a.axes,...b.axes]){
  const length=Math.hypot(x,z);
  if(length===0)continue;
  const project=r=>range(r.rect.map(p=>(p[0]*x+p[2]*z)/length));
  if(!overlap(project(a),project(b)))return false;
 }
 return true;
}
function crossesTrim(h,w,p){
 const x=range(p.points.map(q=>q[0])),y=range(p.points.map(q=>q[1]));
 return h.metrics.details[w.index].items.some(item=>item.parts.some(q=>
  q.depth>p.z+1e-7&&overlap(x,[q.x,q.x+q.width])&&overlap(y,[q.y,q.y+q.height])));
}
function record(ctx,id,w,reason){
 const {h,d,parts,log,boxes}=ctx;
 const opts=ctx.pins.get(id)??settings(d,id);
 if(opts.wall!==undefined&&opts.wall!==w.index)return;
 const candidates=reason?[]:generateParts(ctx,w,id,opts);
 if(!candidates.length)reason||='Нет подходящего места или основания';
 if(id>=74&&id<=108&&candidates.some(p=>crossesTrim(h,w,p)))reason='Пересечение с рамой или наличником 2.0';
 const bounds=candidates.map(p=>envelope(w,p));
 for(const box of bounds){
  const conflict=boxes.find(b=>intersects(b,box));
  if(conflict){reason='Пересечение с '+conflict.key;break}
 }
 if(!reason){
  parts.push(...candidates);
  boxes.push(...bounds.map((b,i)=>({...b,key:candidates[i].key})));
 }
 log.push({id,wall:w.index,status:reason?'skip':'applied',reason:reason||'Размещено',count:reason?0:candidates.length});
}
function groupRequest(ctx,id,why){
 const {d,h,log,parts,boxes}=ctx,opts=ctx.pins.get(id)??settings(d,id);
 const roof=rooftop.ids.includes(id);
 const incompatible=opts.wall!==undefined||opts.floor!==undefined||opts.opening!==undefined;
 if(incompatible)why||='Цельный узел нельзя ограничить одной стеной, этажом или проёмом';
 if(roof&&opts.material&&!exists(rooftop.materials,opts.material))why='Несовместимый материал крыши · '+opts.material;
 if(roof&&(ctx.rooftop||parts.some(p=>[114,115,128,130].includes(p.id))))why||='Занята поверхность крыши';
 let count=0;
 if(!why&&roof){
  const built=rooftop.roofFeature(h,id,opts);
  if(!built)why='Нужна совместимая форма и уклон крыши';
  else{
   ctx.rooftop={id,...built};
   count=built.solids.length;
  }
 }else if(!why){
  const raw=links.linkDecks(h,id,opts);
  const items=raw.map((p,i)=>part(opts.material?{...p,material:opts.material}:p,h.walls[p.wall],id,i));
  const bounds=items.map(p=>envelope(h.walls[p.wall],p));
  if(!items.length||bounds.some(b=>boxes.some(q=>intersects(b,q))))why='Нет свободной пары площадок';
  else{
   count=items.length;
   parts.push(...items);
   boxes.push(...bounds.map((b,i)=>({...b,key:items[i].key})));
  }
 }
 check(!why||!d.required.includes(id),'Деталь '+id+' · '+why);
 log.push({id,wall:null,status:why?'skip':'applied',reason:why||'Размещено',count});
}
function enforceLock(ctx,id){
 const lock=ctx.d.locks?.find(x=>x.id===id);
 if(!lock)return;
 const roof=ctx.rooftop?.id===id?ctx.rooftop:null;
 const parts=roof?roof.solids:ctx.parts.filter(p=>p.id===id);
 check(parts.length===lock.colors.length,'Изменилась опора детали '+id);
 parts.forEach((p,i)=>{p.color=lock.colors[i]});
 if(roof)for(const view of roof.projection)view.color=parts[view.solid].color;
 const state=roof?JSON.stringify(roof):snapshot(ctx.h,id,parts);
 check(state===lock.snapshot,'Изменилась опора или вид детали '+id+' · снимите фиксацию');
}
export function decorate(h){
 const {ids,d,pins}=normalize(h,h.c.decor);
 const ctx={h,d,pins,parts:[],log:[],boxes:[],effects:{}};
 for(const id of ids){
  let reason=skipReason(h,id,d);
  if(rooftop.ids.includes(id)||links.ids.includes(id)){groupRequest(ctx,id,reason);enforceLock(ctx,id);continue}
  if(ctx.rooftop&&[114,115,128,130].includes(id))reason='Занята поверхность крыши';
  if(effects21.includes(id)){applyEffect(ctx,id,reason);continue}
  const start=ctx.parts.length,logStart=ctx.log.length;
  for(const w of h.walls)record(ctx,id,w,reason);
  if(id===35&&ctx.parts.slice(start).filter(p=>p.cut).length!==2){
   ctx.parts.length=start;ctx.boxes.length=start;
   for(const r of ctx.log.slice(logStart))if(r.status==='applied'){
    Object.assign(r,{status:'skip',count:0,reason:'Смежная грань угла недоступна'});
   }
  }
  enforceLock(ctx,id);
  if(d.required?.includes(id)&&!ctx.parts.some(p=>p.id===id)){
   const why=ctx.log.find(r=>r.id===id)?.reason;
   check(false,'Не помещается обязательная деталь '+id+' · '+catalog.get(id).label+' · '+why);
  }
 }
 return {...(ctx.rooftop?{rooftop:ctx.rooftop}:{}),parts:ctx.parts,log:ctx.log,effects:ctx.effects,glassArea:builders.shape.glass(ctx.parts)};
}
// The original balcony has unlabelled trim boxes. Later decks label rails explicitly.
export function resolvePlatforms(h){
 const replaced=new Set(h.decor.parts.map(p=>p.replacesRail).filter(i=>i!==undefined));
 return h.platforms.filter(p=>{
  if(!replaced.has(p.deck))return true;
  return p.part===undefined?p.role!=='trim':!['rail','post'].includes(p.part);
 });
}
export function renderDecor21(T,group,h){
 for(const p of h.decor?.parts??[]){
  const w=h.walls[p.wall],shape=new T.Shape(p.points.map(q=>new T.Vector2(...q)));
  const geometry=new T.ExtrudeGeometry(shape,{depth:p.depth,bevelEnabled:false});
  const [roughness,metalness]=paints[p.material]??[.85,0];
  const material=new T.MeshStandardMaterial({color:p.color,roughness,metalness});
  if(p.lens){
   const lamp=lamp21(h);
   material.emissive.set(lamp.color);
   material.emissiveIntensity=lamp.power;
  }
  const mesh=new T.Mesh(geometry,material);
  mesh.position.set(...localPoint21(w,0,0,p.z));
  mesh.rotation.y=Math.atan2(w.end[1]-w.start[1],w.end[0]-w.start[0]);
  mesh.castShadow=mesh.receiveShadow=true;
  mesh.name=p.key;
  mesh.userData.decor=p;
  group.add(mesh);
 }
}
