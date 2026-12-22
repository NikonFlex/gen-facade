import {writeFileSync,readFileSync} from 'node:fs';
import {isDeepStrictEqual} from 'node:util';
import {dataset,lib,proposals,read,root} from './scan.mjs';
import {generate,elevation21} from '../fresh/synth/core.mjs';
const results=read(root+'results.json'),jobs=read(root+'decisions.json');
const names={neural:'Нейросеть',previous:'Очередь GF8.6',geometry:'Геометрия',greedy:'Порядок по обучению',static:'Сеть без истории',hybrid:'Правила + сеть'};
const houses=dataset().filter(h=>h.split==='test');
const records=Object.fromEntries(houses.map(({id})=>{
 const row=read(root+'rows/'+id+'.json');
 return [id,{base:row.base,results:Object.fromEntries(row.actions.map(a=>[a.code,a.result]))}];
}));
const hasRefusal=d=>d.runs.neural.steps.some(c=>!records[d.house].results[c].ok);
const show=jobs.find(d=>hasRefusal(d)&&d.runs.neural.s===100&&d.runs.neural.s>d.runs.previous.s)
 ??jobs.find(d=>hasRefusal(d)&&d.runs.neural.s===100)??jobs[0];
const item=houses.find(x=>x.id===show.house);
const edited=proposals(item.project,item.widths).get(show.runs.neural.pick);
const h=generate(lib,structuredClone(item.project.input)),after=generate(lib,edited.input);
const wall=h.walls.findIndex((w,i)=>!isDeepStrictEqual(w.openings,after.walls[i].openings));
const picture=house=>'data:image/svg+xml;base64,'+Buffer.from(elevation21(house,house.walls[wall])).toString('base64');
const bundle={extra:read(root+'supplement.json').extra.scores,names,results,jobs,records,example:jobs.indexOf(show),wall:wall+1,images:[picture(h),picture(after)]};
const source=readFileSync(new URL('./view.html',import.meta.url),'utf8');
writeFileSync(root+'index.html',source.replace('/*DATA*/',()=>JSON.stringify(bundle).replaceAll('<','\\u003c')));
