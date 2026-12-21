import {createHash} from 'node:crypto';
import {copyFileSync,mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {elevation21,generate} from '../synth/core.mjs';

const read=file=>JSON.parse(readFileSync(file,'utf8'));
const digest=text=>createHash('sha256').update(text).digest('hex');
const blocks=['3.0','score','random','rules'];


function elevation(lib,input){
 const h=generate(lib,input);
 return elevation21(h,h.walls[0]);
}

function renderer(lib,dir,draw){
 const images=new Map();
 return project=>{
  if(project.version!=='2.5'||!project.input)throw Error('Нужен проект 2.5');
  const key=JSON.stringify(project.input);
  if(images.has(key))return images.get(key);
  const svg=draw(lib,project.input).replace(/\sdata-[\w-]+="[^"]*"/g,'');
  if(/<text|<title|<desc|NaN|Infinity|aria-label/.test(svg))throw Error('Проверьте подписи и геометрию фасада');
  const image='facades/'+digest(svg)+'.svg';
  writeFileSync(join(dir,image),svg);
  images.set(key,image);
  return image;
 };
}

function former(rows,style){
 return rows.filter(r=>r.style===style).map(({href})=>{
  const hash=new URL(href,'https://example.org/').hash;
  if(!hash.startsWith('#gf25='))throw Error('Неверная ссылка галереи 3.0');
  return JSON.parse(decodeURIComponent(hash.slice('#gf25='.length)));
 });
}

function round(rows,baseline,render,main='mmr'){
 const key={};
 const trials=rows.map(({style,label,methods})=>{
  const pair=[main,baseline].map(method=>{
   if(methods[method]?.length!==5)throw Error(`Профиль ${style}, ${method}. Нужно 5 проектов`);
   // Remove generation order before the browser shuffles each side independently.
   const names=methods[method].map(render).sort();
   return {method,names};
  });
  const id=digest(JSON.stringify([style,baseline,pair]));
  if(parseInt(id[0],16)%2)pair.reverse();
  key[id]=pair.map(p=>p.method);
  return {id,style,label,sides:pair.map(p=>p.names)};
 });
 return {key,trials};
}

export function build(site,previous,catalog,draw=elevation){
 const dir=join(site,'compare'),gallery=read(previous),rows=read(join(site,'experiment.json'));
 if(!rows.length||new Set(rows.map(r=>r.style)).size!==rows.length)throw Error('Проверьте список профилей');
 mkdirSync(join(dir,'facades'),{recursive:true});
 const render=renderer(read(catalog),dir,draw);
 for(const row of rows)row.methods['3.0']=former(gallery,row.style);
 save(dir,blocks.map(target=>round(rows,target,render)));
}

export function compareShapes(dir,lib,rows){
 mkdirSync(join(dir,'facades'),{recursive:true});
 save(dir,[round(rows,'score',renderer(lib,dir,elevation),'silhouette')]);
 const page=join(dir,'index.html');
 writeFileSync(page,readFileSync(page,'utf8').replace('<main>','<main data-study="wave32">')
  .replace('</svg> GenFacade','</svg> GenFacade 3.2'));
}

function save(dir,sets){
 sets.forEach(({key,trials},i)=>{
  writeFileSync(join(dir,`round-${i+1}.json`),JSON.stringify(trials));
  writeFileSync(join(dir,`key-${i+1}.json`),JSON.stringify(key));
 });
 for(const name of ['index.html','survey.js','compare.css']){
  copyFileSync(new URL(name,import.meta.url),join(dir,name));
 }
}

if(import.meta.url===pathToFileURL(process.argv[1]).href)build(...process.argv.slice(2));
