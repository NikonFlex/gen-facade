// F17. Прямоугольные этажи в метрах. Оси идут слева направо при взгляде снаружи.
export const th=.07;
const eps=1e-8, minHeight=.30;
export const span=o=>[o.offset-o.width/2,o.offset+o.width/2];
export const lengthwise=r=>'SN'.includes(r.side);
const all=s=>s.rows.flatMap(r=>r.windows);
const code=(r,i)=>r.side+(1+r.level)+'.'+(1+i);
function check(ok,message){
 if(!ok)throw new Error(message);
}
function range(x,a,b){
 return Number.isFinite(x)&&x>=a&&x<=b;
}
function keys(o,fields){
 const allowed=fields.split(' ');
 check(Object.keys(o).length===allowed.length&&allowed.every(k=>Object.hasOwn(o,k)),'Состав полей');
}
export function cap(row,gap){
 const [a,b]=span(gap);
 return row.edge+(row.peak-row.edge)*2*Math.min(a,row.length-b)/row.length;
}
function checkRow(r,mode){
 keys(r,'side level pitch edge peak length doors windows');
 check([...'SENW'].includes(r.side)&&[0,1].includes(r.level),'Сторона или этаж');
 check(range(r.pitch,2,6)&&range(r.length,2,60)&&range(r.edge,0,6)&&range(r.peak,r.edge,12),'Габариты');
 check(Array.isArray(r.windows)&&Array.isArray(r.doors),'Нужны списки проёмов');
 check(mode==='given'||!r.windows.length,'Вход содержит оси окон');
 for(const w of r.windows)keys(w,'offset width');
 for(const d of r.doors){
  keys(d,'offset width role');
  check(['door','glazed_door'].includes(d.role)&&cap(r,d)>=2.1-eps,'Недопустимая дверь');
 }
 const gaps=[...r.windows,...r.doors].sort((a,b)=>a.offset-b.offset);
 let x=0;
 for(const gap of gaps){
  const [a,b]=span(gap);
  check(range(gap.offset,0,r.length)&&range(gap.width,.1,r.length)&&a>=Math.max(x,th)-eps&&b<=r.length-th+eps,'Неверный разрыв');
  x=b;
 }
}
function verify(rows,opt){
 keys(opt,'mode rule step width');
 check(['given','blind'].includes(opt.mode)&&['fixed','proportional'].includes(opt.rule),'Режим');
 check(range(opt.step,2,6)&&range(opt.width,.5,2.4),'Шаг или ширина');
 check([4,8].includes(rows.length),'Нужны 4 стороны на этаж');
 for(const row of rows)checkRow(row,opt.mode);
 check(new Set(rows.map(r=>code(r,0))).size===rows.length,'Неоднозначный ряд');
 for(const r of rows){
  check(r.level<rows.length/4&&r.pitch===rows[0].pitch,'Этажи');
  const same=rows.filter(v=>lengthwise(v)===lengthwise(r));
  check(same.every(v=>v.length===r.length),'Стены не сходятся');
 }
}
function proposed(r,opt,skips){
 if(opt.mode==='given')return r.windows;
 const result=[];
 let lo=0;
 const doors=[...r.doors].sort((a,b)=>a.offset-b.offset);
 for(const [hi,end] of [...doors.map(span),[r.length,r.length]]){
  const count=Math.floor((hi-lo)/opt.step+.5);
  if(!count||hi-lo<count*opt.width){
   if(hi>lo)skips.push({side:r.side,level:r.level,lo,hi,count,reason:count?'width':'step'});
  }else{
   for(let i=0;i<count;i++)result.push({offset:lo+(hi-lo)*(i+.5)/count,width:opt.width});
  }
  lo=end;
 }
 return result;
}
export function base(rows,opt){
 verify(rows,opt);
 const skips=[];
 const result=rows.map(r=>{
  const windows=[],gaps=proposed(r,opt,skips);
  const [low,high]=opt.rule==='fixed'?[.9,2.1]:[.30*r.pitch,.75*r.pitch];
  for(const g of gaps){
   const limit=cap(r,g);
   if(high>limit+eps){
    check(opt.mode==='blind','Начальная высота выходит за границу стены');
    skips.push({side:r.side,level:r.level,...g,low,high,limit,reason:'roof'});
   }else if(span(g)[0]<th-eps||span(g)[1]>r.length-th+eps){
    skips.push({side:r.side,level:r.level,...g,low,high,limit,reason:'corner'});
   }else windows.push({...g,low,high,limit,id:code(r,windows.length),adjusted:false});
  }
  return {...r,windows,doors:r.doors.map(d=>({...d,low:0,high:2.1}))};
 });
 return {rows:result,skips,adjusted:[],changed:[],refused:[]};
}
export function fit(low,high,limit){
 if(limit<minHeight)return null;
 const clamp=(v,l,h)=>Math.max(l,Math.min(v,h));
 const a=clamp(low,0,limit-minHeight),b=clamp(high,minHeight,limit);
 if(b-a>=minHeight)return [a,b];
 const t=clamp((low+high-minHeight)/2,0,limit-minHeight);
 return [t,t+minHeight];
}
export function scope(state,request){
 const {id,scope:key}=request;
 const row=state.rows.find(r=>r.windows.some(w=>w.id===id));
 check(row&&['one','row','floor','house'].includes(key),'Неверная область изменения');
 if(key==='one')return [id];
 return state.rows.filter(r=>key==='house'||r===row||(key==='floor'&&r.level===row.level))
  .flatMap(r=>r.windows.map(w=>w.id));
}
export function edit(state,request){
 keys(request,'id scope fit low high');
 const {low,high}=request;
 check(range(low,0,12)&&range(high,low+minHeight-eps,12)&&typeof request.fit==='boolean','Нужна высота от 300 мм');
 const ids=scope(state,request);
 const result={rows:structuredClone(state.rows),skips:state.skips,adjusted:[],changed:[],refused:[]};
 for(const w of all(result).filter(w=>ids.includes(w.id))){
  const moving=high>w.limit+eps;
  const pair=moving?fit(low,high,w.limit):[low,high];
  if(!pair||(moving&&!request.fit)){
   result.refused.push({id:w.id,limit:w.limit});
   continue;
  }
  if(Math.abs(w.low-pair[0])>eps||Math.abs(w.high-pair[1])>eps)result.changed.push(w.id);
  [w.low,w.high]=pair;
  w.adjusted=moving;
 }
 if(result.refused.length)return {...state,changed:[],refused:result.refused};
 result.adjusted=all(result).filter(w=>w.adjusted).map(w=>w.id);
 return state.profile?details(result,state.profile):result;
}
export function replay(rows,opt,requests){
 let result=base(rows,opt);
 for(const request of requests){
  result=edit(result,request);
  check(!result.refused.length,'Неприменимая правка');
 }
 return result;
}
export function extent(w,trim){
 if(trim==='bare')return w;
 return {...w,width:(trim==='wide'?2:1)*w.width+.14,low:w.low-.08,high:w.high+.08};
}
function conflict(row,w){
 const [a,b]=span(w);
 if(a<-eps||b>row.length+eps)return 'corner';
 if(w.low<-eps)return 'floor';
 if(w.high>cap(row,w)+eps)return 'roof';
 if(row.doors.map(span).some(([x,y])=>Math.min(y,b)>Math.max(x,a)+eps))return 'door';
 return null;
}
function profiles(row,kind){
 const kinds=['wide','flat','bare'];
 check(kinds.includes(kind),'Профиль');
 const target=kinds.slice(kinds.indexOf(kind));
 let paths=[{edge:0,cost:0,path:[]}];
 for(const w of row.windows.toSorted((a,b)=>a.offset-b.offset)){
  const next=[];
  const reason=conflict(row,extent(w,kind));
  for(const trim of target){
   const box=extent(w,trim),[a,b]=span(box);
   if(conflict(row,box))continue;
   const best=paths.filter(v=>v.edge<=a+eps).sort((a,b)=>a.cost-b.cost)[0];
   if(!best)continue;
   // Сначала минимум окон без оформления, затем максимум ставней.
   const penalty=trim==='bare'?row.windows.length+1:Number(trim!=='wide');
   const why=trim===kind?null:reason||'neighbor';
   const flatWhy=trim==='bare'&&kind==='wide'?(conflict(row,extent(w,'flat'))||'neighbor'):null;
   next.push({edge:b,cost:best.cost+penalty,path:[...best.path,{...w,trim,why,flatWhy}]});
  }
  check(next.length,'Несовместимые проёмы');
  paths=next;
 }
 return paths.sort((a,b)=>a.cost-b.cost)[0].path;
}
export function details(state,kind){
 const rows=state.rows.map(r=>({...r,windows:profiles(r,kind)}));
 const replaced=all({rows}).filter(w=>w.why).map(w=>w.id);
 return {...state,rows,replaced,profile:kind};
}
