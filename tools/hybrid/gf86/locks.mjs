import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {applyPatch} from '../gf8/gallery/patch.mjs';
import {decide} from './policy.mjs';
import {actual} from '../gf85/policy.mjs';

const plain=text=>text.toLowerCase().replaceAll('ё','е').replace(/\s+/g,' ');
const roof='(?:форм[ауы] )?(?:крыш[ауи]|кровл[яюи])';
const fixed='(?:не (?:меняйте|менять|трогайте|трогать|изменять|изменяйте)|оставьте|сохраните|оставить|сохранить)';
const protectedRoof=new RegExp('(?:^|[^а-я])(?:'+fixed+' '+roof+'|'+roof+' (?:'+fixed+
 '|остается|хороша|устраивает|без изменений|сохраняется|оставляем))(?=$|[^а-я])','gu');

export const roofLock=text=>plain(text).search(protectedRoof)>=0;

export function reroute(text) {
 const request=plain(text).replace(protectedRoof,' ');
 if(/крыш|кровл|скат/.test(request))return null;
 const color=/фалу|falu|шведск\S* красн/.test(request)&&/дерев|древес|дос[ок]/.test(request);
 const garden=/япон|киото/.test(request)&&/свет|освещ/.test(request);
 return color===garden?null:color?1:2;
}

export function ensureLocked(project,t) {
 if(!t.ok)return;
 assert.equal(t.facts.roofChanged,false);
 const next=applyPatch(project,t.patch);
 for(const key of ['roof','rise','fold','order','gableForm','ridgeAt','gf84Slope','gf84Vent','decor'])
  assert.deepEqual(next.input[key],project.input[key],key);
}

function review(record,house) {
 const old=record.runs.expanded;
 const g=reroute(record.text);
 if(g===null)return {id:record.id,blocked:true};
 const [first,idx]=old.steps[0];
 // A veto still spends the first slot. Never try or install the forbidden proposal.
 const run=decide(house.groups,{g:first,idx},g,true);
 const checked=run.steps.filter(([family])=>family===g);
 assert.ok(g!==0&&checked.length>=3);
 for(const [family,index] of checked)ensureLocked(house.project,house.groups[family][index]);
 const row=house.groups[g][run.pick];
 ensureLocked(house.project,row);
 return {id:record.id,blocked:false,firstVetoed:first!==g,checked,pick:run.pick,
  oldS:old.s,s:actual(row,record.target,house.groups[g][0]),oldA:old.a,a:row.a,hash:row.hash};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url) {
 const root='outputs/gf86/';
 const {houses,records,fresh}=JSON.parse(readFileSync(root+'web/data.json'));
 const results=[...records,...fresh].filter(r=>roofLock(r.text)).map(r=>review(r,houses[r.house]));
 writeFileSync(root+'locks.json',JSON.stringify(results,null,2)+'\n');
 console.log(results.length,results.filter(x=>x.blocked||x.oldS!==x.s));
}
