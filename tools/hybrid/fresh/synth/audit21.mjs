// gf#838. See docs/hybrid/gf21/protocol.md for the frozen design.
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {cpus} from 'node:os';
import {resolve} from 'node:path';
import {setImmediate} from 'node:timers/promises';
import {pathToFileURL} from 'node:url';
import {isDeepStrictEqual,parseArgs} from 'node:util';
import {cases,signature} from './capacity.mjs';

const defaults=[5,9,10,37,60,133], total=10000, modes=['A','B','C'];
const hash=()=>createHash('sha256');
const digest=value=>hash().update(JSON.stringify(value)).digest('hex');
const conflict='Деталь 5 обязательна и запрещена';

export function parseOptions(args){
 const {values}=parseArgs({args,options:{baseline:{type:'string'},ids:{type:'string'},limit:{type:'string'}}});
 const ids=values.ids===undefined?defaults:values.ids.split(',').map(Number);
 const limit=Number(values.limit??total);
 if(!Number.isInteger(limit)||limit<1||limit>total)throw Error('--limit 1…10000');
 if(new Set(ids).size!==ids.length||ids.some(i=>!Number.isInteger(i)||i<1||i>183))
  throw Error('--ids 1…183 без повторов');
 return {ids,limit,baseline:values.baseline};
}

function matrix(){
 const frozen={
  stepBack:[[0,0],[1,0],[1,.45],[.82,.45],[.82,.72],[.59,.72],[.59,1],[0,1]],
  notch:[[0,0],[1,0],[1,1],[.68,1],[.55,.69],[.42,1],[0,1]]
 };
 const d99=cases();
 const rows=d99.filter(row=>!['customBay','H'].includes(row.family));
 for(const [family,points] of Object.entries(frozen))
  for(const row of d99.filter(r=>r.family==='bar'))rows.push({...row,family,input:{...row.input,points}});
 if(rows.length!==100)throw Error('Изменилась матрица D99');
 const [entry,window]=d99.find(r=>r.name==='no-gap').input.keep[0].openings;
 return rows.map(({family,name,input})=>{
  if(name==='quiet'||name==='open'){
   const left=name==='quiet';
   const openings=[entry,...[3,4.78].map(u=>({...window,u:left?u:16-u}))];
   delete input.composition;
   input.keep=[{wall:0,openings}];
   name=left?'left':'right';
  }
  if(name==='room'){
   delete input.rooms;
   name='conflict';
  }
  return {family,name,input};
 });
}

export function* attempts({limit=total,ids=defaults}={}){
 const rows=matrix();
 let number=0;
 for(let i=0;i<25;i++)for(const profile of ['tall','wide','narrow','band'])for(const row of rows){
  const clash=row.name==='conflict';
  const decor={items:[...ids],required:clash?[5]:[],forbid:clash?[5]:[],density:4};
  yield {...row,number:++number,input:{...structuredClone(row.input),profile,seed:4001+79*i},decor};
  if(number===limit)return;
 }
}

function expected({family,name},mode){
 if(name==='conflict'&&mode==='C')return conflict;
 if(name==='no-balcony')return 'Для балкона нужен второй этаж';
 if(name==='no-gap')return 'Окно слишком близко к входу';
 if(family==='wings'&&name==='terrace')return 'Крыло должно быть ниже основного дома';
 if(family==='wings'&&name==='up')return 'Земля выше цоколя крыла';
 return null;
}

const eps=1e-9;
const overlap=(a,b)=>a[1]-b[0]>eps&&b[1]-a[0]>eps;
const range=values=>[Math.min(...values),Math.max(...values)];
const rectangle=o=>[[o.u-o.width/2,o.u+o.width/2],[o.b,o.t]];
const box=p=>[range(p.points.map(q=>q[0])),range(p.points.map(q=>q[1])),[p.z,p.z+p.depth]];
const intersects=(a,b)=>a.every((axis,i)=>overlap(axis,b[i]));

// Clip a simple polygon against the four half planes of the opening.
function projected(points,rect){
 for(let axis=0;axis<2;axis++)for(const side of [0,1]){
  const edge=rect[axis][side],out=[];
  let a=points.at(-1);
  for(const b of points){
   const keep=p=>side?p[axis]<=edge:p[axis]>=edge;
   if(keep(a)!==keep(b)){
    const t=(edge-a[axis])/(b[axis]-a[axis]);
    out.push(a.map((x,i)=>x+t*(b[i]-x)));
   }
   if(keep(b))out.push(b);
   a=b;
  }
  if(out.length<3)return false;
  points=out;
 }
 let area=0,a=points.at(-1);
 for(const b of points){
  area+=a[0]*b[1]-b[0]*a[1];
  a=b;
 }
 return Math.abs(area)>2*eps;
}

const pairs=()=>({pairs:0,hits:0});
function within(items,count){
 count.pairs+=items.length*(items.length-1)/2;
 for(let i=1;i<items.length;i++)for(let j=0;j<i;j++)if(intersects(items[i],items[j]))count.hits++;
}
export function intersections(h){
 const result={openings:pairs(),projected:pairs(),boxes:pairs()};
 for(const w of h.walls){
  const rows=w.openings.map(rectangle);
  const parts=h.decor?.parts.filter(p=>p.wall===w.index)??[];
  const boxes=parts.map(box);
  within(rows,result.openings);
  within(boxes,result.boxes);
  result.projected.pairs+=rows.length*parts.length;
  for(const rect of rows)for(let i=0;i<parts.length;i++)
   if(intersects(rect,boxes[i])&&projected(parts[i].points,rect))result.projected.hits++;
 }
 return result;
}

const mm=x=>Math.round(x*1000);
function contour(points,x){
 const vertices=points.map(([u,y])=>[mm(x(u)),mm(y)].join(','));
 // Preserve adjacency, ignore winding and choice of first vertex.
 const edges=vertices.map((v,i)=>[v,vertices.at(i-1)].sort().join('/'));
 return edges.sort();
}
export function mirror(h,flip){
 const x=u=>flip?16-u:u;
 const openings=h.walls[0].openings.map(o=>[o.kind,mm(x(o.u)),mm(o.width),mm(o.b),mm(o.t),o.panes]).sort();
 const parts=(h.decor?.parts??[]).filter(p=>p.wall===0)
  .map(p=>[p.id,mm(p.z),mm(p.depth),p.color,contour(p.points,x)]).sort();
 return {openings,parts};
}

const check=()=>({checked:0,passed:0,failed:[]});
function record(metric,number,ok){
 metric.checked++;
 if(ok)metric.passed++;
 else metric.failed.push(number);
}
const dictionary=()=>Object.create(null);
function add(map,key,number){
 (map[key]??=[]).push(number);
}
function series(){
 return {accepted:0,rejected:0,errors:0,reasons:dictionary(),exceptions:dictionary(),
  expected:check(),repeat:check(),fixed:check(),keep:check(),openings:check(),decor:check(),
  mirror:{openings:check(),parts:check(),empty:0},groups:dictionary(),
  intersections:intersections({walls:[]}),time:[],commonTime:[],inputs:hash()};
}
function call(core,input){
 const copy=structuredClone(input);
 const start=performance.now();
 try{
  const house=core.geometryOnly(core.lib,copy);
  return {status:'accepted',house,ms:performance.now()-start};
 }catch(e){
  const ms=performance.now()-start;
  if(e instanceof core.Constraint)return {status:'rejected',reason:e.message,ms};
  return {status:'errors',reason:String(e),ms};
 }
}
const sameOutcome=(a,b)=>a.status===b.status&&a.reason===b.reason;
const geometry=h=>[h.walls,h.brief.roles,h.planes,h.metrics.glassArea];
function compare(pair,number,a,b){
 record(pair.outcome,number,sameOutcome(a,b));
 if(a.house&&b.house)record(pair.geometry,number,isDeepStrictEqual(geometry(a.house),geometry(b.house)));
}

function validDecor(h){
 const d=h.decor;
 const valid=p=>Number.isInteger(p.id)&&p.id>=1&&p.id<=183&&Number.isInteger(p.wall)&&!!h.walls[p.wall];
 return Array.isArray(d?.parts)&&Array.isArray(d.log)
  &&d.parts.every(p=>valid(p)&&Number.isFinite(p.z)&&Number.isFinite(p.depth)&&p.depth>0
   &&Array.isArray(p.points)&&p.points.length>=3&&p.points.every(q=>Array.isArray(q)&&q.length===2&&q.every(Number.isFinite)))
  &&d.log.every(l=>valid(l)&&['applied','skip'].includes(l.status)&&typeof l.reason==='string');
}
const counters=()=>({houses:0,loggedHouses:0,parts:0,applied:0,skip:0,reasons:dictionary()});
function coverage(catalog,d,number){
 catalog.checked++;
 const get=id=>catalog.ids[id]??=counters();
 const built=new Set(d.parts.map(p=>p.id));
 const applied=new Set(d.log.filter(l=>l.status==='applied').map(l=>l.id));
 const logged=new Set(d.log.map(l=>l.id));
 for(const id of built)get(id).houses++;
 for(const id of logged)get(id).loggedHouses++;
 record(catalog.trace,number,[...built].every(id=>applied.has(id))&&catalog.requested.every(id=>logged.has(id)));
 for(const p of d.parts)get(p.id).parts++;
 for(const l of d.log){
  const item=get(l.id);
  item[l.status]++;
  if(l.status==='skip')item.reasons[l.reason]=(item.reasons[l.reason]??0)+1;
 }
 if(!d.parts.length)catalog.empty++;
}
function appearance(h){
 const c=h.c;
 const parts=(h.decor?.parts??[]).map(p=>JSON.stringify([p.id,p.wall,p.points,p.z,p.depth,p.color])).sort();
 return [c.grid,c.casing,c.colors,c.theme,c.material,c.finish,h.walls.map(w=>w.openings.map(o=>o.panes)),parts];
}

function inspect(s,core,mode,row,input,result,catalog){
 const {number,name,family}=row;
 const {house:h,status,reason,ms}=result;
 const group=s.groups[family+'/'+name]??={attempts:0,accepted:0,checked:0,geometry:new Set(),appearance:new Set(),exact:new Set()};
 group.attempts++;
 s.time.push(ms);
 s[status]++;
 if(status==='rejected')add(s.reasons,reason,number);
 if(status==='errors')add(s.exceptions,reason,number);
 const want=expected(row,mode);
 record(s.expected,number,want===null?status==='accepted':status==='rejected'&&reason===want);
 const replay=call(core,input);
 record(s.repeat,number,sameOutcome(result,replay)&&isDeepStrictEqual(h,replay.house));
 if(name==='left')s.left=null;
 if(!h)return;
 group.accepted++;
 const rows=h.walls.map(w=>w.openings);
 const fixed=call(core,{...input,fixed:rows,roles:h.brief.roles,keep:[],seed:77});
 record(s.fixed,number,!!fixed.house&&isDeepStrictEqual(geometry(h),geometry(fixed.house)));
 for(const item of input.keep??[])for(const [i,o] of item.openings.entries())
  record(s.keep,number,isDeepStrictEqual(rows[item.wall]?.[i],o)&&rows[item.wall].length===item.openings.length);
 if(mode==='C'){
  const ok=validDecor(h);
  record(s.decor,number,ok);
  if(!ok)return;
  coverage(catalog,h.decor,number);
 }
 group.checked++;
 group.geometry.add(digest(signature(rows)));
 const look=digest(appearance(h));
 group.appearance.add(look);
 group.exact.add(digest([geometry(h),look]));
 const counts=intersections(h);
 for(const [key,value] of Object.entries(counts)){
  s.intersections[key].pairs+=value.pairs;
  s.intersections[key].hits+=value.hits;
 }
 record(s.openings,number,!counts.openings.hits);
 if(name==='left')s.left=mirror(h,true);
 if(name==='right'&&s.left){
  const right=mirror(h,false);
  for(const key of ['openings','parts'])record(s.mirror[key],number,isDeepStrictEqual(s.left[key],right[key]));
  if(!s.left.parts.length&&!right.parts.length)s.mirror.empty++;
 }
}

function timing(values){
 values.sort((a,b)=>a-b);
 const count=values.length;
 const quantile=q=>values[Math.ceil(count*q)-1]??null;
 return {count,sumMs:values.reduce((a,b)=>a+b,0),medianMs:quantile(.5),p95Ms:quantile(.95)};
}
function finish(s){
 delete s.left;
 s.inputs=s.inputs.digest('hex');
 s.time=timing(s.time);
 s.commonTime=timing(s.commonTime);
 s.diversity={checked:0,geometry:0,appearance:0,exact:0,duplicates:0};
 for(const g of Object.values(s.groups)){
  for(const key of ['geometry','appearance','exact'])g[key]=g[key].size;
  g.duplicates=g.checked-g.exact;
  for(const key of Object.keys(s.diversity))s.diversity[key]+=g[key];
 }
}
const pair=()=>({outcome:check(),geometry:check()});
export async function audit(baseline,current,{limit=total,ids=defaults,signal}={}){
 const engines={A:baseline,B:current,C:current};
 const catalog={requested:ids,total:183,ids:dictionary(),empty:0,checked:0,trace:check()};
 for(const id of ids)catalog.ids[id]=counters();
 const r={attempts:0,planned:total,complete:false,warmup:10,A:series(),B:series(),C:series(),
  AB:pair(),BC:pair(),conflicts:check(),catalog};
 const inputFor=(row,mode)=>mode==='C'?{...row.input,decor:row.decor}:row.input;
 for(const row of attempts({limit:r.warmup,ids}))for(const mode of modes)call(engines[mode],inputFor(row,mode));
 for(const row of attempts({limit,ids})){
  // Let SIGINT/SIGTERM end the run only between complete triplets.
  await setImmediate();
  if(signal?.aborted)break;
  const {number}=row;
  const results={};
  for(let i=0;i<3;i++){
   const mode=modes[(number-1+i)%3];
   const input=inputFor(row,mode);
   r[mode].inputs.update(JSON.stringify(input)+'\n');
   results[mode]=call(engines[mode],input);
  }
  const {A,B,C}=results;
  compare(r.AB,number,A,B);
  if(row.name==='conflict')record(r.conflicts,number,C.status==='rejected'&&C.reason===conflict);
  else compare(r.BC,number,B,C);
  for(const mode of modes){
   if(A.house&&B.house&&C.house)r[mode].commonTime.push(results[mode].ms);
   inspect(r[mode],engines[mode],mode,row,inputFor(row,mode),results[mode],catalog);
  }
  r.attempts++;
 }
 catalog.covered=ids.filter(id=>catalog.ids[id].parts>0).length;
 catalog.applied=ids.filter(id=>catalog.ids[id].applied>0).length;
 const checks=[r.AB.outcome,r.AB.geometry,r.BC.outcome,r.BC.geometry,catalog.trace];
 for(const mode of modes){
  const s=r[mode];
  finish(s);
  checks.push(s.expected,s.fixed,s.keep,s.repeat,s.openings,s.decor,s.mirror.openings);
 }
 r.failures=checks.reduce((n,c)=>n+c.failed.length,0);
 r.failedAttempts=[...new Set(checks.flatMap(c=>c.failed))].sort((a,b)=>a-b);
 r.complete=r.attempts===total;
 r.interrupted=r.attempts<limit;
 r.calls=modes.reduce((n,mode)=>n+r.warmup+r.attempts+r[mode].repeat.checked+r[mode].fixed.checked,0);
 return r;
}

async function load(url){
 const core=await import(url);
 const library=readFileSync(new URL('./library.json',url));
 if(typeof core.geometryOnly!=='function'||typeof core.Constraint!=='function')throw Error('Нужны geometryOnly и Constraint');
 return {...core,lib:JSON.parse(library),source:{url:url.href,coreSHA256:hash().update(readFileSync(url)).digest('hex'),
  librarySHA256:hash().update(library).digest('hex')}};
}
if(process.argv[1]&&pathToFileURL(resolve(process.argv[1])).href===import.meta.url){
 try{
  const options=parseOptions(process.argv.slice(2));
  const local=new URL('./core.mjs',import.meta.url);
  const a=await load(options.baseline?pathToFileURL(resolve(options.baseline)):local);
  const b=await load(local);
  const start=performance.now();
  const controller=new AbortController();
  for(const signal of ['SIGINT','SIGTERM'])process.once(signal,()=>controller.abort());
  const report=await audit(a,b,{...options,signal:controller.signal});
  report.run={node:process.version,platform:process.platform,arch:process.arch,cpu:cpus()[0]?.model,
   flags:process.execArgv,baseline:a.source,current:b.source,selfCheck:a.source.url===b.source.url,
   elapsedMs:performance.now()-start,maxRSSKiB:process.resourceUsage().maxRSS};
  console.log(JSON.stringify(report));
  if(report.interrupted||report.failures)process.exitCode=1;
 }catch(error){
  console.error(error);
  process.exitCode=2;
 }
}
