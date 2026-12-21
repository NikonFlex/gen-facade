import assert from 'node:assert/strict';
import {cpSync,readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {load} from '../world33/cases.mjs';
import {inspect} from '../corpus33/candidate.mjs';
import {measure} from '../arch34/audit.mjs';
import {siteSvg} from '../arch34/site.mjs';
import {hash} from '../pool32.mjs';
import {sheet} from '../synth/core.mjs';
import {link25} from '../synth/project25.mjs';
import {checkPlan,planSvg} from './plan.mjs';
import {guard,failures} from './joint.mjs';
import {releaseCheck,styleEvidence} from './series.mjs';

const [studio,source,input,site]=process.argv.slice(2);
const {lib}=load(studio);
const json=name=>JSON.parse(readFileSync(name+'.json'));
const save=(name,data)=>writeFileSync(site+'/'+name,typeof data==='string'?data:JSON.stringify(data),{flag:'wx'});
mkdirSync(site);
for(const part of ['studio','annex'])cpSync(source+'/'+part,site+'/'+part,{recursive:true});
for(const part of ['gallery','blind'])cpSync(new URL('./'+part+'/',import.meta.url),
 part==='gallery'?site:site+'/blind',{recursive:true});

function update(card){
 const {id,style}=card,path='houses/'+id+'/',old=source+'/'+path;
 const {audit,project}=json(input+'/'+id);
 const {base,selected,losses,first35}=audit;
 const plan=json(old+'plan'),before=json(old+'project');
 assert.equal(hash(before),card.hash);
 assert.equal(audit.id,id);
 assert.deepEqual(guard(base,selected),[]);
 const {observed,row}=inspect(lib,project,style,id),h=observed.geometry;
 assert.equal(row.signature,card.signature);
 checkPlan(plan,h);
 const final=measure(h,plan.zones);
 assert.equal(final.layout,selected.layout);
 assert.equal(first35.layout,card.comparison.final.layout);
 assert.equal(base.layout,json(old+'audit').facade.previous.layout);
 const prior=card.compare?.href??card.href;
 const comparison={final};
 const evidence=styleEvidence(row,observed.plan.items.map(t=>t.id));
 const source35=readFileSync(old+'sheet.svg','utf8');
 mkdirSync(site+'/'+path,{recursive:true});
 for(const name of ['roof.svg','before.svg','plan.json'])cpSync(old+name,site+'/'+path+name);
 const data={'project.json':project,'observed.json':observed,'sheet.svg':sheet(h),
  'site.svg':siteSvg(observed,card.garage),'first.svg':source35,
  'audit.json':{...audit,comparison,sourceHash:card.hash,evidence,garage:card.garage}};
 for(const f of plan.floors)data['floor'+f.floor+'.svg']=planSvg(plan,h,f.floor);
 for(const [name,value] of Object.entries(data))save(path+name,value);
 const changed=base.layout!==selected.layout;
 const joint={failures:[base,first35,selected].map(failures),light:[base.light,first35.light,selected.light],
  rays:[base.privateRays,first35.privateRays,selected.privateRays],prior,source:card.href,losses,
  known:audit.known,styleChange:audit.styleChange};
 return {...card,joint,evidence,quality:selected.quality,compare:null,comparison,changed,
  lot:observed.garden,hash:hash(project),href:'studio/'+link25(project),windows:row.windows,
  openings:row.openings,applied:row.applied,skipped:row.skipped,labels:observed.house.labels,
  facade:changed?'Положение или ширина окон уточнены в границах комнат.':'Сохранена раскладка победителя 3.4.'};
}
const cards=json(source+'/projects').map(update);
releaseCheck(cards.map(r=>({...r,plan:r.outline})));
save('projects.json',cards);
save('report.json',{training:false,past:json(source+'/report').past,series:'joint',count:cards.length});
