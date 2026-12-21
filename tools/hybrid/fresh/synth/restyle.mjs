// D95 · Перекраска готового дома без изменения задания. Браузер и Node, без импортов.
export const STYLE_KEYS=Object.freeze(['theme','colors','material','secondary','texture','finish','bands','casing']);
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
const plain=v=>!!v&&typeof v==='object'&&!Array.isArray(v);
const list=v=>Array.isArray(v)?v:[];
const CATEGORIES=['task','geometry','openings','roles','glass','rooms'];
const SKIP_TASK=new Set([...STYLE_KEYS,'keep','fixed','roles','rhythm','rooms','target','lightGoal','sightlines']);

// Возвращает новые настройки generate(lib, ...): условия задания берутся из h.c,
// меняются только ключи оформления из STYLE_KEYS, проёмы/роли/ритм фиксируются.
export function restyle(h,style={}){
 if(!plain(h)||!plain(h.c)||!Array.isArray(h.walls))throw new TypeError('restyle: ожидается дом из generate/lib');
 if(style===null||style===undefined)style={};
 if(!plain(style))throw new TypeError('restyle: стиль должен быть объектом');
 const c=h.c,out={...c};
 const palette=c.paletteTarget!=null||c.balanceGoal!=null;
 const fitted=c.casingFit!==null&&c.casingFit!==undefined;
 for(const k of Object.keys(style))if(!STYLE_KEYS.includes(k))throw new TypeError('Неизвестный параметр оформления '+k);
 if(!palette&&(style.theme!==undefined||plain(style.colors)&&!Object.keys(style.colors).length))out.colors={};
 for(const key of STYLE_KEYS){
  if(!own(style,key)||style[key]===undefined)continue;
  if(palette&&(key==='theme'||key==='colors'))continue;
  if(fitted&&key==='casing')continue;
  if(key==='colors')out.colors=plain(style.colors)?{...out.colors,...style.colors}:style.colors;
  else out[key]=style[key];
 }
 out.keep=[];
 out.fixed=h.walls.map(w=>w.openings.map(o=>({...o})));
 if((c.roles===null||c.roles===undefined)&&plain(h.brief)&&Array.isArray(h.brief.roles))out.roles=[...h.brief.roles];
 if(c.rhythm==='auto'&&plain(h.brief)&&typeof h.brief.rhythm==='string')out.rhythm=h.brief.rhythm;
 return structuredClone(out);
}

function taskOf(c){
 const out={};
 for(const k of Object.keys(c))if(!SKIP_TASK.has(k))out[k]=c[k];
 return out;
}
function geometryOf(h){
 return {
  pts:h.pts,eaves:h.eaves,planes:h.planes,
  walls:list(h.walls).map(w=>({index:w.index,start:w.start,end:w.end,length:w.length,top:w.top,ground:w.ground,
   margins:w.margins,block:w.block??null,floors:w.floors??null,join:w.join??null})),
  blocks:list(h.blocks).map(b=>({id:b.id,pts:b.pts,planes:b.planes,walls:b.walls})),
  decks:list(h.decks).map(d=>({wall:d.wall,floor:d.floor,u:d.u,span:d.span,projection:d.projection,cover:d.cover,
   across:d.across??null,otherU:d.otherU??null,base:d.base,pts:d.pts,ground:d.ground})),
  platforms:h.platforms??null
 };
}
function openingsOf(h){
 return list(h.walls).map(w=>list(w.openings).map(o=>({u:o.u,width:o.width,b:o.b,t:o.t,kind:o.kind})));
}
function rolesOf(h){
 return {
  walls:(plain(h.brief)?h.brief.roles:null)??h.c?.roles??null,
  rhythm:(plain(h.brief)?h.brief.rhythm:null)??h.c?.rhythm??null
 };
}
function glassOf(h){
 const walls=list(h.walls),details=list(h.metrics?.details),measured=list(h.metrics?.walls);
 return {
  grid:h.c?.grid??null,
  cuts:h.detail?.cuts??null,
  panes:walls.map(w=>list(w.openings).map(o=>o.panes)),
  items:walls.map((w,i)=>list(details[i]?.items).map(d=>({kind:d.kind,glass:d.glass,cells:list(d.cells).length}))),
  walls:measured.map(w=>({windows:w.windows,glassArea:w.glassArea,windowArea:w.windowArea,exitGlass:w.exitGlass,allGlassRatio:w.allGlassRatio}))
 };
}
function roomsOf(h){
 const c=h.c??{},s=c.sightlines;
 return {
  rooms:c.rooms??[],
  target:c.target??null,
  lightGoal:c.lightGoal??null,
  sightlines:s??null,
  report:list(h.metrics?.rooms).map(r=>({id:r.id??null,floor:r.floor,floorArea:r.floorArea??null,
   glassTarget:r.glassTarget??null,glassToFloor:r.glassToFloor??null,error:r.error??null}))
 };
}
const viewOf=h=>({task:taskOf(h.c),geometry:geometryOf(h),openings:openingsOf(h),roles:rolesOf(h),glass:glassOf(h),rooms:roomsOf(h)});

// Глубокое сравнение: порядок ключей объектов не важен, порядок элементов массивов важен.
function same(a,b){
 if(Object.is(a,b))return true;
 if(typeof a==='number'&&typeof b==='number')return Math.abs(a-b)<=1e-9*Math.max(1,Math.abs(a),Math.abs(b));
 if(Array.isArray(a)&&Array.isArray(b))return a.length===b.length&&a.every((v,i)=>same(v,b[i]));
 if(plain(a)&&plain(b)){
  const ka=Object.keys(a),kb=Object.keys(b);
  return ka.length===kb.length&&ka.every(k=>own(b,k)&&same(a[k],b[k]));
 }
 return false;
}
function diff(a,b,path,category,out){
 if(same(a,b))return;
 if(Array.isArray(a)&&Array.isArray(b)){
  for(let i=0;i<Math.max(a.length,b.length);i++){
   const p=path+'['+i+']';
   if(i>=a.length)out.push({category,path:p,before:undefined,after:b[i]});
   else if(i>=b.length)out.push({category,path:p,before:a[i],after:undefined});
   else diff(a[i],b[i],p,category,out);
  }
  return;
 }
 if(plain(a)&&plain(b)){
  for(const k of [...new Set([...Object.keys(a),...Object.keys(b)])].sort()){
   const p=path?path+'.'+k:k;
   if(!own(a,k))out.push({category,path:p,before:undefined,after:b[k]});
   else if(!own(b,k))out.push({category,path:p,before:a[k],after:undefined});
   else diff(a[k],b[k],p,category,out);
  }
  return;
 }
 out.push({category,path,before:a,after:b});
}

// Проверяет инварианты на двух полученных домах: задание, геометрию, проёмы, роли, стекло и цели комнат.
export function styleDiff(before,after){
 if(!plain(before)||!plain(after)||!Array.isArray(before.walls)||!Array.isArray(after.walls))
  throw new TypeError('styleDiff: нужны два дома из generate/lib');
 const a=viewOf(before),b=viewOf(after),deviations=[],categories={};
 for(const cat of CATEGORIES){
  const found=[];
  diff(a[cat],b[cat],cat,cat,found);
  categories[cat]=found.length;
  deviations.push(...found);
 }
 const walls=list(before.walls);
 const summary={
  ok:deviations.length===0,
  total:deviations.length,
  categories,
  checked:{
   task:Object.keys(a.task).length,
   walls:walls.length,
   blocks:list(before.blocks).length,
   openings:walls.reduce((n,w)=>n+list(w.openings).length,0),
   rooms:list(before.metrics?.rooms).length,
   glassWalls:list(before.metrics?.walls).length
  }
 };
 return {ok:summary.ok,deviations,summary};
}
