import {requireRule as check} from './rules.mjs';
import {blocked} from './wings.mjs';
import {facing,railEnds,screenClear,deckObstructs} from './decks.mjs';
const eps=1e-8;
export const frame={edge:.07,bar:.05,sill:.055,projection:.13,lip:.04};
export function detailSpec(lib,c){
 check(typeof c.grid==='string'&&Object.hasOwn(lib.grids,c.grid),'Неизвестный переплёт');
 check(typeof c.casing==='string'&&Object.hasOwn(lib.casings,c.casing),'Неизвестное обрамление');
 const {cuts}=lib.grids[c.grid],{side,head,depth}=lib.casings[c.casing];
 check(Array.isArray(cuts)&&cuts.length<=8&&cuts.every((v,i)=>Number.isFinite(v)&&v>(cuts[i-1]??0)&&v<1),'Переплёт · проверьте высоты');
 check([side,head,depth].every(v=>Number.isFinite(v)&&v>=0&&v<=.4)&&
  (side===0&&head===0&&depth===0||side>=frame.lip&&head>0&&depth>0),'Размеры обрамления');
 const {minCell,paintReveal}=lib.rules;
 check([minCell,paintReveal].every(x=>Number.isFinite(x)&&x>0&&x<=.4),'Переплёт · настройте ячейку и отступ');
 return {cuts,side,head,depth,minCell,paintReveal};
}
export function minimumWidth(h,panes){
 return Math.max(h.detail.minCell*panes+2*frame.edge+(panes-1)*frame.bar,.12*panes+eps);
}
export function glassArea(o,spec){
 const count=o.kind==='window'?spec?.cuts.length??0:0;
 return (o.width-2*frame.edge-(o.panes-1)*frame.bar)*(o.t-o.b-2*frame.edge-count*frame.bar);
}
function grid(o,s){
 const {width,t,b,u,panes}=o,{edge,bar}=frame;
 const left=u-width/2,low=b+edge,high=t-edge;
 const pitch=(width-2*edge+bar)/panes;
 const xs=Array.from({length:panes-1},(_,i)=>left+edge+(i+1)*pitch-bar/2);
 const free=high-low-s.cuts.length*bar;
 const ys=o.kind==='window'?s.cuts.map((v,i)=>low+free*v+(i+.5)*bar):[];
 function spans(a,centres,z){
  return [a,...centres.map(v=>v+bar/2)].map((start,i)=>[start,(i<centres.length?centres[i]-bar/2:z)-start]);
 }
 return {xs,ys,columns:spans(left+edge,xs,left+width-edge),rows:spans(low,ys,high)};
}
function footprint(o,s){
 const {width,u,b,t,kind}=o,isWindow=kind==='window';
 return {u,kind,width:width+(isWindow?2*Math.max(s.side,frame.lip):0),
  b:isWindow?b-frame.sill:b,t:isWindow?t+s.head:t};
}
const box=(layer,x,y,width,height,depth)=>({layer,x,y,width,height,depth});
function structure(o,g){
 const {edge,bar}=frame,{b,t,width}=o,x=o.u-width/2;
 const parts=[];
 for(const a of [x,x+width-edge])parts.push(box('frame',a,b,edge,t-b,edge));
 for(const y of [b,t-edge])parts.push(box('frame',x+edge,y,width-2*edge,edge,edge));
 for(const u of g.xs)parts.push(box('mullion',u-bar/2,b+edge,bar,t-b-2*edge,bar));
 for(const y of g.ys)for(const [a,w] of g.columns)parts.push(box('transom',a,y-bar/2,w,bar,bar));
 return parts;
}
function cladding(o,s,outer){
 if(o.kind!=='window')return [];
 const x=o.u-outer.width/2;
 const parts=[box('sill',x,outer.b,outer.width,frame.sill,frame.projection)];
 if(s.side){
  for(const a of [x,o.u+o.width/2])parts.push(box('jamb',a,o.b,s.side,o.t-o.b,s.depth));
  parts.push(box('head',x,o.t,outer.width,s.head,s.depth));
 }
 return parts;
}
export function detail(o,s){
 const g=grid(o,s),outer=footprint(o,s);
 const cells=o.kind==='entry'?[]:g.rows.flatMap(([y,height])=>g.columns.map(([x,width])=>({x,y,width,height,ratio:height/width})));
 const parts=[...structure(o,g),...cladding(o,s,outer)];
 const inner={u:o.u,width:o.width,b:o.b,t:o.t};
 return {kind:o.kind,inner,outer,cells,parts,glass:o.kind==='entry'?0:glassArea(o,s),
  ratio:(o.t-o.b)/o.width,outerRatio:(outer.t-outer.b)/outer.width};
}
const overlap=(a,b)=>a.t>b.b+eps&&b.t>a.b+eps;
const gap=(a,b)=>Math.abs(a.u-b.u)-(a.width+b.width)/2;
const edgeGap=(o,w)=>Math.min(o.u,w.length-o.u)-o.width/2;
export function openingCeiling(h,w,o){
 const {c}=h;
 if(o.doubleHeight===undefined||o.doubleHeight===false)return (Math.floor(o.b/c.level)+1)*c.level;
 check(o.doubleHeight===true&&o.kind==='window'&&c.floors===2&&!w.floor&&(w.floors??2)===2,
  'Второй свет требует окна на общей стене двух этажей');
 check(o.b<c.level&&o.t>c.level&&o.t-o.b>o.width,'Второй свет требует вертикального окна через два этажа');
 check(!c.operable&&!c.rooms.some(z=>z.wall===w.index),
  'Второй свет несовместим с створками и поэтажными комнатами этой стены');
 return 2*c.level;
}

function validateEdge(h,w,o,clear,s,verify){
 const p=footprint(o,s);
 // Opening already has its design margin. Check the added material for physical overlap.
 const span=blocked(w,p.b,0,0);
 verify(!span||p.u+p.width/2<=span[0]+eps||p.u-p.width/2>=span[1]-eps,'Обрамление пересекает примыкание крыла');
 verify(screenClear(h,w,p),'Экран в зазоре обрамления');
 verify(edgeGap(p,w)>=-eps&&clear(h,w,p,0),'Обрамление выходит за стену или перекрыто');
 verify(p.t<=openingCeiling(h,w,o)-frame.edge+eps,'Обрамление пересекает перекрытие или карниз');
 for(const deck of h.decks){
  const d=facing(deck,w.index,h.c.coverRatio,Math.max(frame.projection,s.depth));
  if(d.wall!==w.index){
   verify(!deckObstructs(h,w,p,d,0),'Обрамление в зазоре соседней площадки');
   continue;
  }
  if(p.b<d.base+h.r.rail+.04&&p.t>d.base)for(const x of railEnds(d)){
   verify(Math.abs(x-p.u)>=p.width/2+.035-eps,'Обрамление пересекает перила');
  }
  if(Math.abs(d.u-p.u)>=(d.span+p.width)/2-eps)continue;
  const top=d.base+h.c.level;
  verify(!d.cover||p.b>=top-.22-eps||p.t<=top-.38+eps,'Обрамление пересекает навес');
  verify(p.t<=d.base-h.r.slab+eps||p.b>=d.base-eps,'Обрамление пересекает плиту');
 }
}
export function validateDetails(h,w,clear,local=[],reject=null){
 const spec=i=>local[i]?.spec??h.detail;
 for(const [i,o] of w.openings.entries()){
  if(o.kind!=='window')continue;
  const s=spec(i);
  const verify=reject?(ok,reason)=>{if(!ok)reject(i,reason)}:check;
  const {columns,rows}=grid(o,s);
  check([...columns,...rows].every(([,v])=>v>=s.minCell-eps),'Переплёт · слишком малая ячейка');
  validateEdge(h,w,o,clear,s,verify);
  const a=footprint(o,s);
  for(const [j,p] of w.openings.entries()){
   if(i===j)continue;
   const b=footprint(p,spec(j));
   verify(!overlap(a,b)||gap(a,b)>=-eps,'Обрамления пересекаются');
  }
 }
}
function wallDetails(w,s,local=[]){
 const items=w.openings.map((o,i)=>{
  const d=detail(o,local[i]?.spec??s);
  if(local[i])d.casing=local[i].casing;
  return d;
 }),gaps=[];
 for(const [i,a] of items.entries()){
  a.edge={before:edgeGap(a.inner,w),after:edgeGap(a.outer,w)};
  for(let j=i+1;j<items.length;j++){
   const b=items[j];
   if(overlap(a.outer,b.outer))gaps.push({i,j,before:gap(a.inner,b.inner),after:gap(a.outer,b.outer)});
  }
 }
 return {wall:w.index,items,gaps};
}
export const detailReport=h=>h.walls.map(w=>wallDetails(w,h.detail,h.localTrim?.[w.index]));
export const defaultDetail=o=>detail(o,{cuts:[],side:0,head:0,depth:0});
