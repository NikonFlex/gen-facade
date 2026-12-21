import {lab} from './colour.mjs';
import {effects21} from './appearance21.mjs';
import {catalog21} from './registry21.mjs';
import {profiles21} from './styles21.mjs';
import {generate,sheet} from './core.mjs';
import * as core from './core.mjs';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {existsSync,mkdirSync,mkdtempSync,readFileSync,renameSync,rmSync,writeFileSync} from 'node:fs';
import {dirname,join} from 'node:path';
import {pathToFileURL} from 'node:url';

const targets={all:1000,pairs:250,levels:5,styles:24,simple:50,rich:50,complex:50,evening:30};
const effects=new Set(effects21);
const families=new Map(catalog21.map(([id,name])=>[id,name]));
const evening=[133,144,145];
// One choice per competing treatment (frame, door, canopy, light).
const palettes=[
 [5,9,10,37,60,74,133],
 [5,6,7,10,11,38,39,42,49,60,75,133,114,115],
 [1,2,3,9,11,37,43,47,63,75,110,112,113,133],
 [9,10,37,44,51,64,74,109,111,116,117,118,119,134],
 [8,10,11,37,41,42,45,49,67,77,114,115,133],
 [9,11,37,43,50,63,78,109,110,113,136],
 [8,10,22,38,42,52,66,76,133,114,115],
 [9,10,37,65,74,109,111,135,149,156,159,160],
 [9,37,60,74,133],
 [10,37,60,74,133],
 [9,10,37,60,74,133],
 [5,10,37,60,74,133],
 [9,10,37,60,74,109,120,133],
 [9,11,37,59,68,71,74,93,134],
 [8,11,37,42,60,69,75,89,94,99,133],
 [9,37,43,47,63,75,90,95,98,133],
 [9,10,37,44,64,74,93,97,100,134,144,146],
 [1,2,4,9,10,11,37,47,60,78,91,98,133],
 [5,6,7,10,11,37,42,60,74,133,109,111,114,115,116,117,118,119],
];
const extra=[
 {name:'Трапеция',points:[[0,0],[1,0],[.7,1],[.1,1]]},
 {name:'Срез',points:[[0,0],[1,0],[1,.7],[.25,1],[0,1]]},
 {name:'Асимметричный двор',points:[[0,0],[1,0],[1,1],[.7,1],[.7,.45],[.3,.45],[.3,.8],[0,.8]]},
];
const hash=value=>createHash('sha256').update(typeof value==='string'?value:JSON.stringify(value)).digest('hex');
const unique=values=>[...new Set(values)];
const sorted=values=>unique(values).sort((a,b)=>a-b);
const engineDefault={...core,generate};
const partCount=row=>row.h.decor?.parts?.length??0;
export function applied(decor){
 const {parts=[],log=[]}=decor??{};
 const confirmed=log.filter(x=>effects.has(x.id)&&x.status==='applied'&&x.wall===null&&x.count>0);
 const roof=decor?.rooftop?.solids.length?[decor.rooftop]:[];
 return sorted([...parts,...confirmed,...roof].map(x=>x.id));
}
function settings(lib,i){
 let seed=Math.imul(i+1,0x9e3779b1);
 const pick=list=>{
  seed=(Math.imul(seed,1664525)+1013904223)>>>0;
  return list[Math.floor(seed/4294967296*list.length)];
 };
 const plans=Object.keys(lib.plans).filter(key=>key!==lib.holdout);
 if(!plans.length)throw Error('Нет планов вне контрольной группы');
 const index=i%(plans.length+extra.length);
 const custom=extra[index-plans.length];
 const c={plan:plans[index]??plans[0],points:custom?.points??null,seed:i+21,
  theme:+pick(Object.keys(lib.themes)),material:pick(Object.keys(lib.materials)),
  roof:pick(Object.keys(lib.roofs)),profile:pick(Object.keys(lib.profiles)),deck:'none'};
 for(const [key,values] of Object.entries(lib.sampling))c[key]=pick(values);
 return c;
}
function base(c){
 const {decor,...rest}=c;
 return rest;
}
function geometry(h){
 return hash(h.walls.map(w=>[w.start,w.end,w.top,w.ground,w.openings.map(({u,b,t,width,panes,kind})=>[u,b,t,width,panes,kind])]));
}
function render(state,c){
 const {engine,lib}=state;
 try{
  const h=engine.generate(lib,c),w=h.walls[0];
  const svg=(engine.elevation21??engine.wallImage)(h,w);
  if(!/^\s*<svg\b/.test(svg)||!svg.includes('</svg>')||/NaN|Infinity/.test(svg))throw Error('Некорректный SVG');
  const ids=applied(h.decor);
  const view=hash(svg);
  return {h,svg,ids,view,geometry:geometry(h),config:hash(h.c),base:hash(base(h.c))};
 }catch(error){
  if(!(error instanceof core.Constraint))throw error;
  state.reject(error.message);
  return null;
 }
}
function groupsFor(row){
 const {ids,h}=row,groups=[];
 const physical=ids.filter(id=>!effects.has(id));
 if(ids.length<=2&&h.c.floors<=2)groups.push('simple');
 if(physical.length>=6)groups.push('rich');
 const familiesUsed=unique(physical.map(id=>families.get(id)));
 if(physical.length>=5&&familiesUsed.length>=4&&h.c.decor.items.every(id=>ids.includes(id)))groups.push('complex');
 if(h.decor?.effects?.time==='evening'&&ids.includes(145)&&evening.every(id=>h.c.decor.items.includes(id)))groups.push('evening');
 return groups;
}
function describe(lib,row){
 const {h,config,geometry,ids,view}=row,c=h.c;
 const plan=c.points?extra.find(x=>hash(x.points)===hash(c.points)).name:lib.plans[c.plan].name;
 const skips=(h.decor?.log??[]).filter(x=>x.status==='skip').map(({id,wall,reason})=>({id,wall,reason}));
 return {id:'gf21-'+config.slice(0,16),c,geometry,view,ids,partCount:partCount(row),skips,plan,roof:lib.roofs[c.roof],
  time:h.decor?.effects?.time??'day',colors:[h.colors.main,h.colors.trim,h.colors.accent],
  groups:groupsFor(row)};
}
function asset(state,row){
 const file='views/'+row.view.slice(0,24)+'.svg';
 if(!state.files.has(file)){
  state.save(file,row.svg);
  state.files.add(file);
 }
 return file;
}
function sameHouse(row,plain){
 return plain&&row.base===plain.base&&row.geometry===plain.geometry;
}
function attachPair(state,row,card){
 if(card.groups.includes('levels')&&card.c.decor.density<4)return;
 if(!row.ids.length||state.paired.size>=targets.pairs||state.paired.has(row.base))return;
 const plain=render(state,base(row.h.c));
 if(!sameHouse(row,plain)||plain.ids.length||row.view===plain.view)return state.reject('pair-mismatch');
 if(state.beforeViews.has(plain.view))return state.reject('duplicate-before');
 card.before={c:plain.h.c,image:asset(state,plain),sheetHash:hash(sheet(plain.h))};
 card.groups.push('pairs');
 state.paired.add(row.base);
 state.beforeViews.add(plain.view);
}
function add(state,row,group,style){
 if(!row||state.cards.length>=state.limit)return;
 if(state.views.has(row.view)||state.configs.has(row.config))return state.reject('duplicate');
 const card=describe(state.lib,row);
 card.groups=card.groups.filter(k=>state.counts[k]<targets[k]);
 if(group)card.groups.push(group);
 if(style)card.style=style;
 card.image=asset(state,row);
 attachPair(state,row,card);
 state.views.add(row.view);
 state.configs.add(row.config);
 state.cards.push(card);
 for(const key of card.groups)state.counts[key]++;
 state.counts.all++;
}
function densitySeries(state,c,items){
 const plain=render(state,c);
 if(!plain)return null;
 const rows=[],views=new Set();
 for(let density=0;density<5;density++){
  const row=render(state,{...c,decor:{items,density}});
  if(!row||!sameHouse(row,plain)||views.has(row.view))return null;
  if(row.h.c.decor?.density!==density||hash(sorted(row.h.c.decor.items))!==hash(sorted(items)))return null;
  if(density&&partCount(row)<=partCount(rows.at(-1)))return null;
  views.add(row.view);
  rows.push(row);
 }
 return rows;
}
// Keep the same light wall and dark trim in both controlled series.
function comparisonTheme(lib){
 const contrast=lib.themes.map(({colors})=>lab(colors.main)[0]-lab(colors.trim)[0]);
 return contrast.indexOf(Math.max(...contrast));
}
function levels(state){
 if(state.limit<5)return;
 const lists=state.lists.filter(x=>x.length>=4&&!x.some(id=>effects.has(id))).sort((a,b)=>b.length-a.length);
 if(!lists.length)return;
 for(let i=0;i<32;i++){
  const items=lists[i%lists.length];
  const c={...settings(state.lib,i),theme:comparisonTheme(state.lib),floors:2,grade:0,width:14,pitch:3.2};
  const rows=densitySeries(state,c,items);
  if(!rows)continue;
  for(const row of rows)add(state,row,'levels');
  return;
 }
 state.reject('no-five-levels');
}
function styles(state){
 const profiles=state.lib.gallery21?.styles??[];
 if(!profiles.length)return;
 const c={...settings(state.lib,0),theme:comparisonTheme(state.lib),width:14,floors:2,grade:0,roof:'gable',rise:3.9,deck:'terrace',span:5,profile:'wide',
  decks:[{wall:0,u:2,span:3,projection:1.6,floor:1,cover:true}]};
 const plain=render(state,c);
 const used=new Set();
 for(const {name,source,items,theme=c.theme,material=c.material} of profiles){
  if(state.counts.styles>=targets.styles||state.cards.length>=state.limit)break;
  if(!name||!source||used.has(name)||!items?.length||!items.every(id=>state.available.has(id))){
   state.reject('unsupported-style');
   continue;
  }
  const row=render(state,{...c,theme,material,decor:{items,density:4}});
  if(!row||row.geometry!==plain?.geometry||row.view===plain?.view||!row.ids.length)state.reject('style-mismatch');
  else{
   add(state,row,'styles',{name,source});
   used.add(name);
  }
 }
}
function combination(state,i){
 const {lists,available,counts}=state;
 if(i%4===0&&counts.evening<targets.evening&&evening.every(id=>available.has(id)))return {items:evening,density:4};
 if(!lists.length)return null;
 const list=lists[(Math.floor(i/4)+i%4)%lists.length];
 if(i%4===1&&counts.simple<targets.simple){
  const accents=[37,60,74,133,9,10,5].filter(id=>available.has(id));
  if(accents.length)return {items:[accents[Math.floor(i/4)%accents.length]],density:4};
 }
 if(i%4===2||counts.complex<targets.complex||counts.rich<targets.rich)return {items:list,density:4};
 return {items:list,density:1+i%3};
}
function fill(state){
 for(let i=0;i<state.limit*5&&state.cards.length<state.limit;i++){
  const c=settings(state.lib,i+64),decor=combination(state,i);
  if(decor?.items.includes(10))c.floors=Math.max(2,c.floors);
  if(decor?.items.some(id=>id>=89&&id<=108))c.deck=c.floors>1?'both':'terrace';
  const row=render(state,decor?{...c,decor}:c);
  if(row)add(state,row);
 }
}
// Spread the single-house studies over the grid, preserving the order inside each study.
function distribute(cards){
 const studies=cards.filter(x=>x.groups.includes('levels')||x.groups.includes('styles'));
 if(!studies.length||studies.length===cards.length)return cards;
 const rest=cards.slice(studies.length),step=Math.max(1,Math.floor(cards.length/(studies.length+1)));
 for(const [i,x] of studies.entries())rest.splice((i+1)*step,0,x);
 return rest;
}
function summary(state){
 const {cards,counts,rejections}=state;
 const distinct=fn=>unique(cards.map(fn)).length;
 const distribution=fn=>cards.reduce((map,x)=>{
  const key=fn(x);
  map[key]=(map[key]??0)+1;
  return map;
 },Object.create(null));
 const diversity={plans:distinct(x=>x.plan),roofs:distinct(x=>x.roof),themes:distinct(x=>x.c.theme),
  materials:distinct(x=>x.c.material),geometry:distinct(x=>x.geometry),combinations:distinct(x=>x.ids.join()),
  views:state.views.size,configs:state.configs.size,positions:sorted(cards.flatMap(x=>x.ids))};
 const frequencies={plan:distribution(x=>x.plan),roof:distribution(x=>x.roof),floors:distribution(x=>x.c.floors),
  parts:distribution(x=>x.partCount),time:distribution(x=>x.time)};
 const missing=Object.fromEntries(Object.keys(targets).map(k=>[k,Math.max(0,targets[k]-counts[k])]));
 const available=sorted([...state.available]);
 const unseen=available.filter(id=>!diversity.positions.includes(id));
 return {version:'2.1',targets,limit:state.limit,counts,missing,rejections,available,unseen,diversity,frequencies,cards:distribute(cards)};
}
export function collect(lib,{engine=engineDefault,limit=targets.all,save=()=>{}}={}){
 if(!Number.isInteger(limit)||limit<1||limit>targets.all)throw Error('Размер серии от 1 до 1000');
 if(!lib.themes?.length||!Object.keys(lib.materials??{}).length)throw Error('Нужен собранный catalog.json');
 const available=new Set(engine.available21??[]);
 const sets=palettes.map(items=>items.filter(id=>available.has(id)));
 const lists=[...new Map(sets.filter(x=>x.some(id=>!effects.has(id))).map(x=>[x.join(),x])).values()];
 if(!lists.length)for(const id of available)lists.push([id]);
 const counts=Object.fromEntries(Object.keys(targets).map(k=>[k,0])),rejections=Object.create(null);
 const reject=why=>{rejections[why]=(rejections[why]??0)+1};
 const state={engine,lib,limit,save,available,lists,counts,rejections,reject,cards:[],
  files:new Set(),views:new Set(),configs:new Set(),paired:new Set(),beforeViews:new Set()};
 levels(state);
 styles(state);
 fill(state);
 if(!state.cards.length)throw Error('Нет допустимых вариантов '+JSON.stringify(rejections));
 return summary(state);
}
function build(file,out,limit){
 if(!file||!out)throw Error('node gallery21.mjs catalog.json outputDirectory [limit]');
 if(existsSync(out))throw Error('Выберите новую папку для галереи');
 const raw=readFileSync(file,'utf8'),lib=JSON.parse(raw);
 mkdirSync(dirname(out),{recursive:true});
 const tmp=mkdtempSync(join(dirname(out),'.gf21-'));
 try{
  const save=(path,text)=>writeFileSync(join(tmp,path),text);
  mkdirSync(join(tmp,'views'));
  lib.gallery21??={styles:profiles21.map(p=>({name:p.label,items:p.items,source:'gf#837 · '+p.id}))};
  const data=collect(lib,{limit,save});
  data.catalogHash=hash(raw);
  data.builderHash=hash(readFileSync(new URL(import.meta.url),'utf8'));
  data.coreHash=hash(readFileSync(new URL('core.mjs',import.meta.url),'utf8'));
  const html=readFileSync(new URL('gallery21.html',import.meta.url),'utf8');
  data.pageHash=hash(html);
  try{data.revision=execFileSync('git',['rev-parse','HEAD'],{cwd:new URL('.',import.meta.url),encoding:'utf8',stdio:'pipe'}).trim()}
  catch{data.revision=null}
  save('manifest.json',JSON.stringify(data));
  save('index.html',html);
  renameSync(tmp,out);
  const {cards,...report}=data;
  console.log(JSON.stringify(report));
 }catch(error){
  rmSync(tmp,{recursive:true,force:true});
  throw error;
 }
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [, ,file,out,n]=process.argv;
 build(file,out,n===undefined?targets.all:Number(n));
}
