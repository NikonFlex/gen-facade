// gf#825. Sizes from transfer.tsv, room membership and corner offsets from transfer.md.
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
import lib from './synth/library.json' with {type:'json'};
import {Constraint,geometryOnly,sheet} from './synth/core.mjs';
import {ids} from './synth/trim21.mjs';

const colors={main:'#efe3ca',trim:'#fafafa',accent:'#49635a',plinth:'#999999',roof:'#643320'};
const catalog={...lib,themes:[{colors}],materials:{slats:{}}};
const base={plan:'bar',width:12,depth:8,floors:1,level:3.2,grade:0,deck:'none',seed:23,theme:0,texture:false};
const entry={kind:'entry',u:6,b:0,t:lib.rules.doorTop,width:lib.rules.door,panes:1};
// Integer tenths of a millimetre until the final conversion to metres.
const units={in:254,mm:10};
const metres=n=>n/10000;
const inch=n=>n*units.in;
const front=n=>metres(base.width*10000-inch(n));
const side=n=>metres(inch(n));

function schedule(){
 const url=new URL('../../../docs/hybrid/gf21/transfer.tsv',import.meta.url);
 const [header,...lines]=readFileSync(url,'utf8').trimEnd().split(/\r?\n/);
 const fields=header.split('\t'),rows=new Map();
 for(const line of lines){
  const values=line.split('\t');
  assert.equal(values.length,fields.length);
  const row=Object.fromEntries(fields.map((k,i)=>[k,values[i]]));
  assert.ok(!rows.has(row.id),row.id);
  rows.set(row.id,row);
 }
 return rows;
}

function fixtures(rows){
 function window(id,wall,u,assumedU=false){
  const {unit,width,height,area_each,head,bottom}=rows.get(id);
  const factor=units[unit];
  assert.ok(factor&&width>0&&height>0&&width*height===Number(area_each),id);
  const assumed=assumedU?['u']:[];
  assert.equal(head==='NA',bottom==='NA');
  if(head==='NA')assumed.push('b','t');
  else assert.equal(head-bottom,Number(height));
  const b=bottom==='NA'?8000:bottom*factor;
  return {id,wall,assumed,u,width:metres(width*factor),b:metres(b),t:metres(b+height*factor)};
 }
 return {
  P:[window('P-W1',0,2,true),window('P-W2',3,6,true)],
  S:[window('S-A',0,front(56)),window('S-A',0,front(98)),window('S-D',1,side(66))],
  SL:[window('S-A',0,1,true),window('S-A',0,3,true),window('S-B',3,6,true)],
  G:[window('G-A',0,front(78)),window('G-B',1,side(72))]
 };
}

export function measure(expected,actual){
 return ['u','width','b','t'].map(k=>{
  const delta=(actual[k]-expected[k])*1000;
  assert.ok(Number.isFinite(delta));
  return Math.round(delta*1e8)/1e8||0;
 });
}

// Read local glass rectangles in sheet order, independently of h.walls.
function glass(markup,color){
 const rect=/<rect x="([^"]+)" y="([^"]+)" width="([^"]+)" height="([^"]+)" fill="([^"]+)"\/>/g;
 return [...markup.matchAll(rect)].filter(m=>m[5]===color).map(([,x,y,width,height])=>
  ({u:+x+width/2,width:+width,b:-y-height,t:-y}));
}

function inspect(h,windows,targets,id){
 const svg=sheet(h);
 assert.ok(svg.startsWith('<svg ')&&svg.endsWith('</svg>')&&!/NaN|Infinity/.test(svg));
 const walls=svg.split(/<text [^>]+>Стена \d+ · /).slice(1);
 assert.equal(walls.length,h.walls.length);
 const panes=walls.map(w=>glass(w,h.colors.glass));
 const parts=h.decor?.parts??[];
 const applied=[],skipped=[],geometry=[],deltas=[];
 for(const [i,{wall,opening}] of targets.entries()){
  geometry.push(measure(windows[i],h.walls[wall].openings[opening]));
  deltas.push(measure(windows[i],panes[wall][opening-(wall===0?1:0)]));
  if(!id)continue;
  const found=parts.filter(p=>p.id===id&&p.wall===wall&&p.opening===opening);
  if(found.length){
   for(const p of found)assert.ok(walls[wall].includes('data-gf21="'+p.key+'"><polygon '));
   applied.push(i);
  }else{
   const log=h.decor.log.find(r=>r.id===id&&r.wall===wall);
   skipped.push({i,reason:log?.status==='skip'?log.reason:'Нет частей у окна, причина не указана'});
  }
 }
 assert.equal(panes.flat().length,windows.length);
 return {id,geometry,svg:deltas,applied,skipped,sheet:createHash('sha256').update(svg).digest('hex')};
}

function construct(windows,id){
 const fixed=[[{...entry}],[],[],[]];
 const targets=windows.map(({wall,u,width,b,t})=>{
  const opening=fixed[wall].push({kind:'window',panes:1,u,width,b,t})-1;
  return {wall,opening};
 });
 return {targets,h:geometryOnly(catalog,{...base,fixed,decor:id?{items:[id]}:null})};
}

function run(windows,id){
 let result;
 try{
  result=construct(windows,id);
 }catch(error){
  if(error instanceof Constraint)return {id,rejected:error.message};
  throw error;
 }
 return inspect(result.h,windows,result.targets,id);
}

export function experiment(){
 const report={};
 for(const [key,windows] of Object.entries(fixtures(schedule()))){
  report[key]={windows,runs:[null,...ids].map(id=>run(windows,id))};
 }
 return report;
}

if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const [key,id,...extra]=process.argv.slice(2);
 if(!key)console.log(JSON.stringify(experiment(),null,2));
 else{
  const rooms=fixtures(schedule());
  assert.ok(Object.hasOwn(rooms,key)&&ids.includes(Number(id))&&!extra.length,'Expected room and trim ID');
  process.stdout.write(sheet(construct(rooms[key],Number(id)).h));
 }
}
