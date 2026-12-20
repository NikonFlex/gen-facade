// f571b3df predates deck IDs. Compare every original platform field, including geometry.
const platformGeometry=h=>h.platforms.map(({deck,...box})=>box);
// Feed unmodified --mix outputs of f571b3df. Never resample a rejected input.
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import assert from 'node:assert/strict';
import {generate,Constraint,wallImage} from './core.mjs';
import {measureHouse} from './openings.mjs';
const [base,output]=process.argv.slice(2);
const read=file=>JSON.parse(readFileSync(file,'utf8'));
const lib=read(new URL('./library.json',import.meta.url));
const p=v=>(100*v).toFixed(1)+'%';
const median=values=>{
 if(!values.length)return null;
 const a=values.slice().sort((x,y)=>x-y);
 return (a[Math.floor(a.length/2)]+a[Math.floor((a.length-1)/2)])/2;
};
function summarize(phase,h){
 const m=h.metrics;
 const yard=m.walls.filter(w=>w.role==='garden');
 const garden=yard.length?yard.reduce((n,w)=>n+w.windowArea,0)/yard.reduce((n,w)=>n+w.wallArea,0):null;
 return {phase,windows:m.windows,frequency:m.frequency,windowRatio:m.windowRatio,glassRatio:m.glassRatio,
  openRatio:m.openRatio,noWindows:m.noWindows,blank:m.blank,front:m.walls[0].windowRatio,garden,
  allWindows:Number(!m.noWindows),walls:m.walls.length,longest:Math.max(...m.walls.flatMap(w=>w.levels.map(l=>l.longestBlank)))};
}
function pair(old){
 const input=old.c;
 const catalog={...lib,materials:{[input.material]:old.material},defaults:{...lib.defaults,secondary:input.material},themes:{[input.theme]:{colors:old.colors,accent_trim:old.colors.door}}};
 const replay={};
 for(const [mode,settings] of Object.entries({legacy:{composition:'legacy'},fixed:{fixed:old.walls.map(w=>w.openings)}})){
  try{
   const same=generate(catalog,{...input,...settings});
   assert.deepEqual(same.walls,old.walls);
   assert.deepEqual(platformGeometry(same),old.platforms);
  }catch(e){
   if(!(e instanceof Constraint)||!e.message.includes('Ограждение'))throw e;
   replay[mode]=e.message;
  }
 }
 const fresh=generate(catalog,input);
 assert.deepEqual(fresh.pts,old.pts);
 assert.equal(JSON.stringify(fresh.planes),JSON.stringify(old.planes));
 assert.deepEqual(platformGeometry(fresh),old.platforms);
 assert.deepEqual(fresh.colors,old.colors);
 assert.deepEqual(generate(catalog,{...input,roles:fresh.brief.roles,fixed:fresh.walls.map(w=>w.openings)}).walls,fresh.walls);
 old.metrics=measureHouse({...old,brief:fresh.brief});
 return {fresh,replay};
}
function compare(split,count){
 const root=join(base,split),entries=read(join(root,'manifest.json'));
 assert.equal(entries.length,count);
 const rows=[],examples=new Map();
 for(const entry of entries){
  const old=read(join(root,'house-'+entry.seed+'.json'));
  assert.equal(old.c.seed,entry.seed);
  assert.equal(old.c.plan==='court',split==='court');
  const row={split,seed:entry.seed,plan:old.c.plan};
  try{
   const {fresh,replay}=pair(old);
   row.replay=replay;
   rows.push({...row,before:summarize('before',old),after:summarize('after',fresh),choice:fresh.choice.selected});
   if(!examples.has(row.plan))examples.set(row.plan,{old,fresh});
  }catch(e){
   if(!(e instanceof Constraint))throw e;
   rows.push({...row,rejection:e.message});
  }
 }
 for(const phase of ['before','after']){
  const accepted=rows.filter(r=>!r.rejection).map(r=>r[phase]);
  const med=k=>median(accepted.map(a=>a[k]).filter(x=>x!==null));
  const sum=k=>accepted.reduce((total,x)=>total+x[k],0);
  const fields=['windows','frequency','windowRatio','glassRatio','front','garden','longest'];
  console.log(split,phase,accepted.length+'/'+count,'all',sum('allWindows'),'blank',sum('blank')+'/'+sum('walls'),
   Object.fromEntries(fields.map(k=>[k,med(k)])));
 }
 for(const mode of ['legacy','fixed'])console.log('old conflicts',split,mode,rows.filter(r=>r.replay?.[mode]).length);
 console.log('selected',Object.fromEntries([...new Set(rows.map(r=>r.choice??r.rejection))].map(k=>[k,rows.filter(r=>(r.choice??r.rejection)===k).length])));
 return {rows,examples:[...examples.values()]};
}
function pane(h,w){
 const m=h.metrics.walls[w.index];
 const url='data:image/svg+xml;base64,'+Buffer.from(wallImage(h,w)).toString('base64');
 return '<div><img alt="Стена '+(w.index+1)+'" src="'+url+'"><small>'+m.windows+' ок. · проёмы окон '+p(m.windowRatio)+' · стекло '+p(m.glassRatio)+'</small></div>';
}
function example({old,fresh}){
 const head=(label,h)=>'<div><b>'+label+' · '+h.metrics.windows+' ок.</b><br>'+p(h.metrics.windowRatio)+' стены</div>';
 const start='<section><h2>'+lib.plans[old.c.plan].name+' · '+old.c.seed+'</h2><header>'+head('До',old)+head('После',fresh)+'</header>';
 return start+old.walls.map((w,i)=>'<h3>'+(i+1)+' · '+lib.layout.roles[fresh.brief.roles[i]].name+' · '+w.length.toFixed(2)+' м</h3><article>'+
  pane(old,w)+pane(fresh,fresh.walls[i])+'</article>').join('')+'</section>';
}
const runs=[compare('standard',128),compare('court',32)];
const rows=runs.flatMap(r=>r.rows);
const samples=runs.flatMap(r=>r.examples);
mkdirSync(output,{recursive:true});
writeFileSync(join(output,'measurements.json'),JSON.stringify(rows,null,2));
const page=readFileSync(new URL('./pairs.html',import.meta.url),'utf8');
writeFileSync(join(output,'index.html'),page.replace('<!--examples-->',samples.map(example).join(''))
 .replace('<!--conflicts-->',rows.filter(r=>r.replay?.fixed).length).replace('<!--count-->',rows.length));
