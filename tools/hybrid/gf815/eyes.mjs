import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {createInterface} from 'node:readline';
import {isDeepStrictEqual} from 'node:util';
import {pathToFileURL} from 'node:url';
import {elevation21,generate} from '../fresh/synth/core.mjs';
import {lib} from '../gf88/scan.mjs';
import {menu} from '../gf811/menu.mjs';
import {signals} from '../gf814/render.mjs';
import {restore} from '../gf814/report.mjs';
import {items} from './scan.mjs';

export function eligibility(xs,ys){
 assert.equal(xs.length,ys.length);
 if(isDeepStrictEqual(xs,ys))return 'same';
 if(xs.some((o,j)=>o.b!==ys[j].b||o.t!==ys[j].t))return 'vertical';
 if(xs.filter(o=>o.kind==='window').length<2)return 'single';
 return 'horizontal';
}

export function raster(h,w,box){
 const [width,height]=box;
 const view=[-.5,.5-height/40,width/40,height/40].join(' ');
 const input=elevation21(h,h.walls[w]).replace(/viewBox="[^"]+"/,'viewBox="'+view+'"');
 return execFileSync('rsvg-convert',['-w',String(width),'-h',String(height),'-b','white'],{input}).toString('base64');
}

function frames(h,next){
 const boxHeight=Math.ceil(h.c.level*h.c.floors*40)+40;
 const config={level:h.c.level,floors:h.c.floors,tolerance:h.r.axisTolerance};
 const samples=[],skips=[];
 for(const [w,{openings:before,length,top}] of h.walls.entries()){
  const kind=eligibility(before,next.walls[w].openings);
  if(kind==='same')continue;
  if(kind!=='horizontal'){skips.push({w,kind});continue}
  const box=[Math.ceil(length*40)+40,boxHeight];
  samples.push({before,w,wall:{length,top},config,box,source:raster(h,w,box),image:raster(next,w,box)});
 }
 return {samples,skips};
}

function verdict({samples,skips},positions){
 assert.equal(samples.length,positions.length);
 const tests=samples.map(({w,before,wall,config},i)=>{
  const predicted=restore(before,positions[i]);
  return {w,...signals(before,predicted,wall,config)};
 });
 return {walls:samples.length,skips,tests,veto:tests.some(r=>r.vertical>0||r.mirror>0)};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const all=items('test');
 let id,options,h,pending;
 for await(const line of createInterface({input:process.stdin})){
  const request=JSON.parse(line);
  if(pending){
   console.log(JSON.stringify(verdict(pending,request)));
   pending=null;
   continue;
  }
  if(request.id!==id){
   id=request.id;
   const item=all.find(v=>v.id===id);
   options=menu(item).options;
   h=generate(lib,structuredClone(item.project.input));
  }
  const opt=options.get(request.code);
  assert.ok(opt.modes.includes('linked'));
  pending=frames(h,generate(lib,structuredClone(opt.project.input)));
  console.log(JSON.stringify(pending.samples));
 }
 assert.ok(!pending);
}
