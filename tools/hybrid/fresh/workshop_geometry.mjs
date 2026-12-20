// Проверяет всю матрицу F17 отдельно от Python. Не требует браузера.
import {readFileSync,writeFileSync} from 'node:fs';
import {geometry,solid,skin} from './drawing.mjs';
import {sheet} from './paper.mjs';
import {capture,restore} from './workshop_file.mjs';
import assert from 'node:assert/strict';

const read=k=>JSON.parse(readFileSync('tmp/hybrid/fresh/viewer/workshop/'+k+'.json'));
const projects=read('projects');
const report={runs:0,faces:0,blocks:0,triangles:0,svgWindows:0,skippedCommands:0,maxAreaError:0};
const det=([x,y,z],[a,b,c],[u,v,w])=>x*(b*w-c*v)+y*(c*u-a*w)+z*(a*v-b*u);
const area=ps=>ps.reduce((s,[x,y],i)=>{
 const [a,b]=ps[(i+1)%ps.length];return s+(x*b-y*a)/2;
},0);
function volume(vertices){
 let v=0;
 for(let i=0;i<vertices.length;i+=3){
  const [a,b,c]=vertices.slice(i,i+3);
  assert.notDeepEqual(a,b);assert.notDeepEqual(b,c);assert.notDeepEqual(a,c);
  v+=det(a,b,c)/6;
 }
 assert.ok(v>1e-12,'Нулевой объём или обратная ориентация');
 report.blocks++;report.triangles+=vertices.length/3;
}
function walls(model){
 for(const f of model.faces){
  const gross=f.length*(f.edge+f.peak)/2;
  const openings=f.gaps.reduce((s,g)=>s+g.width*(g.high-g.low),0);
  let net=0;
  for(const p of f.parts){
   if(p.kind==='wall')net+=area(p.points);
   volume(solid(model,f,p));
  }
  const error=Math.abs(gross-net-openings);
  report.maxAreaError=Math.max(error,report.maxAreaError);
  assert.ok(error<1e-8);
  report.faces++;
 }
 for(const p of model.roof)volume(skin(p.map(([x,y,z])=>[x,y,z+.125]),p));
}
function verify(t){
 const {key,opt,request,rows,refused,trim}=t;
 const {title:name,author,hip,hash,url}=projects[key];
 const plan=read(key+'-'+opt.mode);
 const source={key,hash:hash[opt.mode],options:opt,author,url};
 const changes=request&&!refused.length?[request]:[];
 if(refused.length)report.skippedCommands++;
 const state={changes,profile:trim,palette:'chalk'};
 const file=capture(source,plan,state);
 assert.deepEqual(file.rows,rows);
 assert.deepEqual(restore(source,plan,JSON.parse(JSON.stringify(file))),state);
 const model=geometry(t,hip);
 walls(model);
 const svg=sheet(model,{palette:state.palette,name,author,mode:opt.mode});
 const count=rows.flatMap(r=>r.windows).length;
 assert.equal((svg.match(/data-window=/g)||[]).length,count);
 assert.doesNotMatch(svg,/undefined|NaN|Infinity|<script/);
 report.svgWindows+=count;report.runs++;
}
const trials=readFileSync('tmp/hybrid/fresh/workshop.jsonl','utf8').trim().split('\n');
for(const line of trials)verify(JSON.parse(line));
assert.equal(report.runs,2808);
writeFileSync('docs/hybrid/workshop-geometry.json',JSON.stringify(report,null,2)+'\n');
console.log(report);
