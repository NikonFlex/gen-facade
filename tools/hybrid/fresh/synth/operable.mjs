import {requireRule} from './rules.mjs';
const eps=1e-8;
const modes=['unknown','fixed','swing','slide'];
function check(ok,msg){requireRule(ok,'Створки · '+msg)}
function fields(p,keys){
 check(p&&typeof p==='object'&&!Array.isArray(p)&&Object.keys(p).every(k=>keys.includes(k)),'проверьте поля ведомости');
}
function configure(d,columns,preset,edit){
 const cells=d.cells.map(({width,height},i)=>{
  const col=i%columns;
  const mode=preset==='slide'&&(col%2||col+1===columns)?'fixed':preset;
  return {mode,area:width*height};
 });
 if(edit){
  check(edit.columns===columns&&edit.rows===cells.length/columns,'изменилась сетка окна');
  check(Array.isArray(edit.cells)&&edit.cells.length,'нужны ячейки');
  const seen=new Set();
  for(const p of edit.cells){
   fields(p,['index','mode','travel','direction']);
   check(Number.isInteger(p.index)&&cells[p.index]&&!seen.has(p.index),'номер или повтор ячейки');
   seen.add(p.index);
   check(modes.includes(p.mode),'механизм ячейки');
   if('direction' in p)check(p.mode==='slide'&&['left','right','up','down'].includes(p.direction),'направление сдвига');
   if('travel' in p)check(p.mode==='slide'&&Number.isFinite(p.travel)&&p.travel>0&&p.travel<=1,'ход створки');
   Object.assign(cells[p.index],p);
  }
 }
 const receivers=new Set();
 return cells.map(({mode,area,travel=1,direction='right'},i)=>{
  let motion={};
  if(mode==='slide'){
   const col=i%columns;
   const target={left:col?i-1:-1,right:col+1<columns?i+1:-1,up:i+columns,down:i-columns}[direction];
   check(cells[target]?.mode==='fixed'&&!receivers.has(target),'нужна отдельная соседняя глухая секция');
   receivers.add(target);
   motion={direction,target};
  }
  const fraction=mode==='slide'?travel:mode==='fixed'?0:mode==='swing'?1:null;
  return {mode,...motion,area,fraction,openableArea:fraction===null?null:area*fraction};
 });
}
function totals(items){
 const cells=items.flatMap(o=>o.cells);
 const knownArea=cells.reduce((a,c)=>a+(c.openableArea??0),0);
 const unknown=cells.filter(c=>c.mode==='unknown');
 const sum=key=>items.reduce((a,o)=>a+o[key],0);
 return {windows:items.filter(o=>o.kind==='window').length,windowArea:sum('windowArea'),glassArea:sum('glassArea'),
  exits:items.filter(o=>o.kind==='exit').length,exitGlass:sum('exitGlass'),knownArea,
  unknownGlass:unknown.reduce((a,c)=>a+c.area,0),openableArea:unknown.length?null:knownArea};
}
export function schedule(h){
 const p=h.c.operable;
 fields(p,['preset','rooms','windows']);
 const {preset='unknown',rooms:rules={},windows=[]}=p;
 const zones=h.metrics.rooms??[];
 fields(rules,zones.map(r=>r.id).filter(Boolean));
 check([preset,...Object.values(rules)].every(v=>modes.includes(v)),'способ открывания');
 check(Array.isArray(windows),'список окон');
 const pending=new Set(windows);
 check(pending.size===windows.length,'повтор окна');
 for(const e of windows){
  fields(e,['wall','floor','u','columns','rows','cells']);
  check(Number.isFinite(e.u),'ось окна');
 }
 const walls=h.walls.map(w=>w.openings.map((o,i)=>{
  const floor=Math.floor(o.b/h.c.level+eps)+1;
  const room=zones.findIndex(r=>r.floor===floor&&r.zones.some(z=>z.wall===w.index&&o.u>=z.from-eps&&o.u<=z.to+eps));
  const id=zones[room]?.id;
  const policy=id&&Object.hasOwn(rules,id)?rules[id]:preset;
  const d=h.metrics.details[w.index].items[i],win=o.kind==='window';
  const edit=win&&windows.find(e=>e.wall===w.index&&e.floor===floor&&Math.abs(e.u-o.u)<eps);
  if(edit)pending.delete(edit);
  return {kind:o.kind,room:room<0?null:room,floor,u:o.u,windowArea:win?o.width*(o.t-o.b):0,
   glassArea:win?d.glass:0,exitGlass:o.kind==='exit'?d.glass:0,cells:win?configure(d,o.panes,policy,edit):[]};
 }));
 check(!pending.size,'нет такого окна или повтор адреса');
 const items=walls.flat();
 const rooms=zones.map(({id,floor},i)=>({id,floor,...totals(items.filter(o=>o.room===i))}));
 const pairs=[];
 const sign=x=>Math.abs(x)<eps?0:Math.sign(x);
 rooms.forEach((a,i)=>rooms.slice(i+1).forEach((b,j)=>{
  const gross=sign(a.windowArea-b.windowArea);
  const free=a.openableArea===null||b.openableArea===null?null:sign(a.openableArea-b.openableArea);
  pairs.push({a:i,b:i+1+j,gross,free,state:free===null?'unknown':!gross||!free?'tie':gross===free?'same':'inverse'});
 }));
 return {walls,rooms,pairs,...totals(items),unknownPairs:pairs.filter(p=>p.state==='unknown').length,
  inversions:pairs.filter(p=>p.state==='inverse').length};
}
export function sashMarks(d,row){
 return row.cells.map(({mode,direction},i)=>{
  const {x,y,width:w,height:t}=d.cells[i];
  const slide={right:'M2 5H8M6 3L8 5L6 7',left:'M8 5H2M4 3L2 5L4 7',up:'M5 8V2M3 4L5 2L7 4',down:'M5 2V8M3 6L5 8L7 6'}[direction];
  const path={fixed:'M3 5H7',unknown:'M5 4V6',swing:'M1 1L9 5L1 9',slide}[mode];
  return '<path data-sash="'+mode+'" transform="translate('+x+' '+(-y-t)+') scale('+w/10+' '+t/10+')" d="'+path+'" stroke="#123b47" fill="none" stroke-width=".28"/>';
 }).join('');
}
