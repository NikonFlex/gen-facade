import {requireRule} from './rules.mjs';

const eps=1e-8;
export const DEFAULT_MIN_HEIGHT=1.9;
export const DEFAULT_MIN_WIDTH=.6;
const sum=list=>list.reduce((s,x)=>s+x,0);
const finite=v=>typeof v==='number'&&Number.isFinite(v);

export function passageParameters(options,widthArg){
 let minHeight=DEFAULT_MIN_HEIGHT,minWidth=DEFAULT_MIN_WIDTH;
 if(typeof options==='number'){
  minHeight=options;
  if(typeof widthArg==='number')minWidth=widthArg;
 }else if(options&&typeof options==='object'&&!Array.isArray(options)){
  requireRule(Object.keys(options).every(k=>['minHeight','minWidth'].includes(k)),'Крылья · неизвестный параметр опыта');
  if(options.minHeight!==undefined)minHeight=options.minHeight;
  if(options.minWidth!==undefined)minWidth=options.minWidth;
 }else requireRule(options==null,'Крылья · параметры опыта');
 requireRule(finite(minHeight)&&minHeight>0,'Крылья · порог высоты прохода должен быть положительным числом');
 requireRule(finite(minWidth)&&minWidth>0,'Крылья · минимальная ширина прохода должна быть положительным числом');
 return {minHeight,minWidth};
}

function validateHouse(h){
 requireRule(h&&typeof h==='object'&&!Array.isArray(h),'Крылья · ожидается дом');
 requireRule(h.c&&typeof h.c==='object'&&Number.isInteger(h.c.floors)&&h.c.floors>0,'Крылья · нужно число этажей');
 requireRule(Array.isArray(h.walls)&&Array.isArray(h.blocks)&&Array.isArray(h.decks),'Крылья · нужны стены, крылья и площадки');
 requireRule(finite(h.c.level)&&h.c.level>0,'Крылья · нужен уровень этажа');
 for(const b of h.blocks){
  requireRule(b&&Number.isInteger(b.id)&&Number.isInteger(b.wall)&&b.wall>=0&&b.wall<h.walls.length&&
   Number.isInteger(b.floors)&&b.floors>=1,'Крылья · неверное примыкание');
  const host=h.walls[b.wall];
  requireRule(host&&host.join&&host.join.id===b.id&&host.join.floors===b.floors,'Крылья · стык не совпадает с крылом');
 }
}

function planOnFloor(h,floor){
 const plan=h.c.sightlines;
 const sight=h.metrics?.sightlines;
 if(!plan||!sight||plan.partitions===null||!Array.isArray(plan.partitions)||sight.known===false)return null;
 if(plan.floor!==floor||sight.floor!==floor)return null;
 const raw=plan.joins??[];
 requireRule(Array.isArray(raw),'Крылья · стыки задаются массивом');
 const map=new Map();
 for(const j of raw){
  requireRule(j&&Number.isInteger(j.wall)&&j.wall>=0&&j.wall<h.walls.length&&Array.isArray(j.doors)&&!map.has(j.wall),
   'Крылья · неверный стык в плане');
  map.set(j.wall,j.doors);
 }
 return map;
}

function doorRecord(d,index){
 requireRule(d&&typeof d==='object'&&!Array.isArray(d),'Крылья · неверный проём стыка');
 requireRule([d.from,d.to,d.bottom,d.top].every(finite)&&d.to-d.from>eps&&d.bottom>=-eps&&d.top>d.bottom+eps,
  'Крылья · границы проёма стыка');
 return {index,from:d.from,to:d.to,width:Math.max(0,d.to-d.from),bottom:Math.max(0,d.bottom),top:d.top,
  height:d.top-Math.max(0,d.bottom)};
}

function classifyJoin(h,block,floor,known,planMap,minHeight,minWidth){
 const wall=h.walls[block.wall],join=wall.join;
 const base=(floor-1)*h.c.level;
 if(!known)return emptyJoin(h,block,floor,true);
 const raw=planMap?.get(wall.index)??[];
 const doors=raw.map((d,i)=>doorRecord(d,i));
 const passages=[],highThresholds=[],lowOpenings=[],narrow=[];
 for(const d of doors){
  const fromFloor=d.bottom<=eps;
  const tall=d.height+eps>=minHeight;
  const wide=d.width+eps>=minWidth;
  if(fromFloor&&d.height>eps&&tall&&wide)passages.push({...d,kind:'passage'});
  else if(!fromFloor)highThresholds.push({...d,kind:'highThreshold'});
  else if(!tall)lowOpenings.push({...d,kind:'lowOpening'});
  else narrow.push({...d,kind:'narrow'});
 }
 const windows=wall.openings.flatMap((o,index)=>{
  if(o.kind!=='window'||o.b<base-eps||o.b>=base+h.c.level-eps)return [];
  const lo=o.u-o.width/2,hi=o.u+o.width/2;
  if(hi<=join.from+eps||lo>=join.to-eps)return [];
  return [{wall:wall.index,index,kind:o.kind,from:lo,to:hi,width:o.width,bottom:o.b-base,top:o.t-base}];
 });
 const widths=passages.map(p=>p.width);
 return {
  wall:wall.index,block:block.id,from:join.from,to:join.to,floor,present:true,known:true,
  blank:doors.length===0,count:passages.length,widths,totalWidth:sum(widths),passages,
  highThresholds,lowOpenings,narrow,windows,
 };
}

function emptyJoin(h,block,floor,present){
 const wall=h.walls[block.wall],join=wall.join;
 return {
  wall:wall.index,block:block.id,from:join.from,to:join.to,floor,present,known:false,
  blank:null,count:null,widths:null,totalWidth:null,passages:null,
  highThresholds:null,lowOpenings:null,narrow:null,windows:null,
 };
}

function floorSummary(floor,known,joins){
 if(!known)return {floor,known:false,joins,count:null,widths:null,totalWidth:null,
  passages:null,highThresholds:null,lowOpenings:null,narrow:null,windows:null};
 const active=joins.filter(j=>j.present&&j.known);
 const all=key=>active.flatMap(j=>j[key].map(o=>({...o,wall:j.wall})));
 const passages=all('passages');
 const widths=passages.map(p=>p.width);
 return {
  floor,known:true,joins,count:passages.length,widths,totalWidth:sum(widths),
  passages,
  highThresholds:all('highThresholds'),lowOpenings:all('lowOpenings'),
  narrow:all('narrow'),windows:all('windows'),
 };
}

function externalLinks(h){
 const links=[];
 for(const d of h.decks){
  if(d.across===undefined||d.across===null)continue;
  requireRule(Number.isInteger(d.floor)&&d.floor>=1&&d.floor<=h.c.floors,'Крылья · неверный этаж веранды');
  const a=h.walls[d.wall],b=h.walls[d.across];
  if(!a||!b)continue;
  const fromBlock=a.block??0,toBlock=b.block??0;
  if(fromBlock===toBlock)continue;
  const m=h.metrics.decks[d.id];
  const doors=[m,m.other].map(end=>({wall:end.wall,...end.door}));
  const width=Math.min(...doors.map(x=>x.width));
  links.push({
   deck:d.id??null,floor:d.floor,wall:a.index,across:b.index,
   blocks:[fromBlock,toBlock],fromBlock,toBlock,span:d.span,width,doors,
   projection:d.projection,cover:d.cover,
  });
 }
 links.sort((a,b)=>(a.deck??0)-(b.deck??0));
 const byFloor=Array.from({length:h.c.floors},(_,i)=>{
  const floor=i+1,list=links.filter(l=>l.floor===floor);
  return {floor,count:list.length,links:list};
 });
 const widths=links.map(l=>l.width).filter(finite);
 return {
  count:links.length,links,floors:byFloor,widths,totalWidth:sum(widths),
  totalSpan:sum(links.map(l=>l.span??0)),
 };
}

function blockSummary(h){
 return h.blocks.map(b=>({
  id:b.id,wall:b.wall,from:b.from,to:b.to,depth:b.depth,floors:b.floors,roof:b.roof,rise:b.rise,
 }));
}

export function wingLinks(h,options={},widthArg){
 validateHouse(h);
 const {minHeight,minWidth}=passageParameters(options,widthArg);
 const floors=[];
 for(let floor=1;floor<=h.c.floors;floor++){
  const planMap=planOnFloor(h,floor);
  const known=!!planMap;
  const joins=h.blocks.map(b=>floor<=b.floors
   ?classifyJoin(h,b,floor,known,planMap,minHeight,minWidth)
   :emptyJoin(h,b,floor,false));
  floors.push(floorSummary(floor,known,joins));
 }
 return {
  minHeight,minWidth,
  floors,
  blocks:blockSummary(h),
  external:externalLinks(h),
 };
}

function sameNumbers(a,b,tol=1e-7){
 return Array.isArray(a)&&Array.isArray(b)&&a.length===b.length&&
  a.every((x,i)=>typeof x==='number'&&typeof b[i]==='number'&&Math.abs(x-b[i])<=tol);
}
function samePoints(a,b,tol=1e-7){
 return Array.isArray(a)&&Array.isArray(b)&&a.length===b.length&&
  a.every((p,i)=>Array.isArray(p)&&Array.isArray(b[i])&&sameNumbers(p,b[i],tol));
}
function wingKey(b){
 return {id:b.id,wall:b.wall,from:b.from,to:b.to,depth:b.depth,floors:b.floors,roof:b.roof,rise:b.rise};
}
function compatible(a,b){
 requireRule(a.c.floors===b.c.floors&&a.c.level===b.c.level,'Крылья · изменены этажи');
 requireRule(Array.isArray(a.pts)&&a.pts.length>=3&&samePoints(a.pts,b.pts),'Крылья · сравнение: изменён контур');
 requireRule(a.blocks.length===b.blocks.length,'Крылья · сравнение: изменено крыло');
 for(const [i,block] of a.blocks.entries()){
  const other=b.blocks[i],x=wingKey(block),y=wingKey(other);
  requireRule(Object.keys(x).every(k=>x[k]===y[k])&&samePoints(block.pts,other.pts),
   'Крылья · сравнение: изменено крыло');
 }
}

function deltaOf(before,after,known){
 return known&&finite(before)&&finite(after)?after-before:null;
}

export function compareWingLinks(before,after,options={},widthArg){
 validateHouse(before);
 validateHouse(after);
 compatible(before,after);
 const b=wingLinks(before,options,widthArg);
 const a=wingLinks(after,options,widthArg);
 const floorsCount=Math.max(b.floors.length,a.floors.length);
 const floors=[];
 for(let floor=1;floor<=floorsCount;floor++){
  const fb=b.floors[floor-1],fa=a.floors[floor-1];
  const known=!!fb?.known&&!!fa?.known;
  const countBefore=fb?fb.count:null,countAfter=fa?fa.count:null;
  const widthBefore=fb?fb.totalWidth:null,widthAfter=fa?fa.totalWidth:null;
  const joins=[];
  for(const jb of fb?.joins??[]){
   const ja=fa?.joins.find(j=>j.wall===jb.wall&&j.block===jb.block)??null;
   const jk=jb.known===true&&ja?.known===true;
   joins.push({
    wall:jb.wall,block:jb.block,present:jb.present,known:jk,
    before:jb.count,after:ja?.count??null,delta:deltaOf(jb.count,ja?.count??null,jk),
    beforeWidth:jb.totalWidth,afterWidth:ja?.totalWidth??null,
    widthDelta:deltaOf(jb.totalWidth,ja?.totalWidth??null,jk),
   });
  }
  const eb=b.external.floors[floor-1]?.count??0,ea=a.external.floors[floor-1]?.count??0;
  floors.push({
   floor,known,before:countBefore,after:countAfter,delta:deltaOf(countBefore,countAfter,known),
   beforeWidth:widthBefore,afterWidth:widthAfter,widthDelta:deltaOf(widthBefore,widthAfter,known),
   joins,external:{before:eb,after:ea,delta:ea-eb},
  });
 }
 const active=floors.filter(f=>f.joins.some(j=>j.present));
 const knownFloors=active.filter(f=>f.known);
 const aggregate=key=>knownFloors.length?sum(knownFloors.map(f=>f[key])):null;
 const comparable={
  floors:knownFloors.map(f=>f.floor),
  before:aggregate('before'),
  after:aggregate('after'),
  delta:aggregate('delta'),
  beforeWidth:aggregate('beforeWidth'),
  afterWidth:aggregate('afterWidth'),
  widthDelta:aggregate('widthDelta'),
 };
 const complete=active.length>0&&active.every(f=>f.known);
 const total={
  known:complete,
  before:complete?comparable.before:null,
  after:complete?comparable.after:null,
  delta:complete?comparable.delta:null,
  beforeWidth:complete?comparable.beforeWidth:null,
  afterWidth:complete?comparable.afterWidth:null,
  widthDelta:complete?comparable.widthDelta:null,
 };
 return {
  floors,comparable,total,
  before:total.before,after:total.after,delta:total.delta,
  beforeWidth:total.beforeWidth,afterWidth:total.afterWidth,widthDelta:total.widthDelta,
  external:{
   before:b.external.count,after:a.external.count,delta:a.external.count-b.external.count,
   beforeWidth:b.external.totalWidth,afterWidth:a.external.totalWidth,
   widthDelta:a.external.totalWidth-b.external.totalWidth,
   linksBefore:b.external.links,linksAfter:a.external.links,
  },
 };
}
