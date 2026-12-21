import {readFileSync,writeFileSync,mkdirSync,cpSync} from 'node:fs';
import {load} from '../world33/cases.mjs';
import {studio} from '../corpus33/studio.mjs';
import {slots,releaseCheck} from './series.mjs';
import {studioGarage} from './garage.mjs';
import {render} from './observe.mjs';

const [source,dir,site]=process.argv.slice(2);
const {lib}=load(source);
const read=name=>JSON.parse(readFileSync(dir+'/'+name+'.json'));
const write=(name,value)=>writeFileSync(site+'/'+name,typeof value==='string'?value:JSON.stringify(value),{flag:'wx'});
mkdirSync(site);
mkdirSync(site+'/studio');
studio(source,site);
const html=site+'/studio/index.html';
writeFileSync(html,studioGarage(readFileSync(html,'utf8')).replaceAll('Галерея 3.3','Галерея 3.5'));
cpSync(new URL('./gallery/',import.meta.url),site,{recursive:true});
const rows=slots.map(({id})=>{
 const {card,data}=render(lib,read(id+'-pick'));
 const root='houses/'+id+'/';
 mkdirSync(site+'/'+root,{recursive:true});
 for(const [name,value] of Object.entries(data))write(root+name,value);
 console.log(id,card.roof,card.scheme);
 return card;
});
releaseCheck(rows.map(r=>({...r,plan:r.outline})));
write('projects.json',rows);
write('report.json',read('report'));
