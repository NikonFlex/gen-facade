// Pick a single window catalogue for a whole proposal, before measuring the facade.
// All horizontal arithmetic here uses 5 cm units, including half-unit centres.
const grid=x=>Math.round(x*20);
const onGrid=x=>Math.abs(x*20-grid(x))<1e-6;
const win=o=>o.kind==='window';
const average=values=>Math.round(values.reduce((a,b)=>a+b)/values.length);

export function checkGrid(fixed){
 const sizes=new Set();
 for(const row of fixed){
  for(const o of row){
   if(![o.u-o.width/2,o.width,o.b,o.t].every(onGrid))throw Error('Проём вне сетки');
   if(win(o))sizes.add([grid(o.width),grid(o.t-o.b)].join('/'));
  }
  const windows=row.filter(win).sort((a,b)=>a.u-b.u);
  windows.slice(1).forEach((b,i)=>{
   const a=windows[i],gap=b.u-a.u;
   if(gap<=.1500001&&(gap>1e-7||Math.abs(b.width-a.width)>1e-7))
    throw Error('Несовместимые оси окна');
  });
 }
 if(!sizes.size||sizes.size>3)throw Error('Неверное число типоразмеров');
}

function item(h,w,o){
 const floor=1+Math.floor(o.b/h.c.level);
 const z=h.c.rooms.find(r=>r.wall===w.index&&r.floor===floor&&o.u>r.from&&o.u<r.to);
 if(!z)throw Error('Нет комнаты окна');
 const role=['living','bath'].includes(z.use)?z.use:'standard';
 const left=Math.max(z.from+h.r.pier/2,w.margins[0],.5);
 const right=Math.min(z.to-h.r.pier/2,w.length-w.margins[1],w.length-.5);
 const neighbours=w.openings.filter(p=>p!==o&&floor===1+Math.floor(p.b/h.c.level));
 const space=Math.min(...neighbours.map(p=>Math.abs(p.u-o.u)-.5));
 const cap=Math.min(2*(o.u-left),2*(right-o.u),Math.max(o.width,space),o.width+.3);
 return {o,role,floor,cap:Math.floor(20*cap+1e-7)};
}

function catalogueSizes(entries){
 const groups=Map.groupBy(entries,e=>e.role);
 for(const [role,items] of groups){
  const width=Math.max(12,Math.min(average(items.map(e=>e.o.width*20)),...items.map(e=>e.cap)));
  const sill={living:6,bath:30,standard:19}[role];
  for(const e of items){
   const b=grid(e.o.b),bottom=grid(e.base)+sill;
   const height=role==='bath'?18:grid(e.o.t)-bottom;
   if(Math.abs(b-bottom)>4||height<18)throw Error('Отметки окна вне каталога');
   Object.assign(e,{width,bottom,height});
  }
 }
}

// Aligned openings must keep the same width when the decoder snaps both storeys.
// Merge their width limits only. Their room-specific heights remain independent.
function align(groups,entries){
 for(const axis of groups){
  const roles=new Set(axis.map(e=>e.role));
  if(roles.size<2)continue;
  const shared=entries.filter(e=>roles.has(e.role));
  const width=Math.min(...shared.map(e=>e.width));
  for(const e of shared)e.width=width;
 }
}

export function catalogue(h){
 const map=new Map(),groups=[];
 for(const wall of h.walls){
  const items=wall.openings.filter(win).map(o=>item(h,wall,o)).sort((a,b)=>a.o.u-b.o.u);
  let group;
  for(const e of items){
   e.base=(e.floor-1)*h.c.level;
   if(!group||e.o.u-group.at(-1).o.u>.18){group=[];groups.push(group)}
   group.push(e);
   map.set(e.o,e);
  }
 }
 const entries=[...map.values()];
 catalogueSizes(entries);
 for(let i=0;i<3;i++)align(groups,entries);
 for(const group of groups){
  const width=group[0].width;
  const center=average(group.map(e=>20*e.o.u-width/2))+width/2;
  for(const e of group)e.center=center;
 }
 const fixed=h.walls.map(w=>w.openings.map(o=>{
  if(!win(o)){
   const width=o.kind==='entry'?18:24;
   return {...o,width:width/20,u:(Math.round(o.u*20-width/2)+width/2)/20,b:grid(o.b)/20,t:grid(o.t)/20};
  }
  const {center,width,bottom,height}=map.get(o);
  if(Math.abs(o.width-width/20)>.5000001)throw Error('Изменение ширины окна более 50 см');
  return {...o,width:width/20,u:center/20,b:bottom/20,t:(bottom+height)/20};
 }));
 checkGrid(fixed);
 return fixed;
}

// A local refinement may move an axis or propose another width from the catalogue.
// Never add a fourth size or change a height after selecting the catalogue.
export function refineGrid(fixed){
 const rows=fixed.map(row=>row.map(o=>{
  if(!win(o))return o;
  const width=grid(o.width);
  return {...o,width:width/20,u:(Math.round(o.u*20-width/2)+width/2)/20};
 }));
 checkGrid(rows);
 return rows;
}
