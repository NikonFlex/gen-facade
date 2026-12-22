import {test} from 'node:test';
import assert from 'node:assert/strict';
import {gate,menu,select} from '../tools/hybrid/gf84/policy.mjs';
import {adaptStudio} from '../tools/hybrid/gf84/install.mjs';
import {readFileSync} from 'node:fs';

const base={input:{roof:'flat',rise:.4,decor:{items:[127,128]},secondary:'wood',finish:'entry'}};
const applied=[128,109,111,116,117,118,119];
test('Только необязательный парапет может исчезнуть',()=>{
 const r={applied:[127,128],codes:[]};
 assert.equal(gate(r,base.input.decor,applied),'');
 for(const id of applied)assert.ok(gate(r,base.input.decor,applied.filter(x=>x!==id)));
 assert.ok(gate({...r,codes:[127]},base.input.decor,applied));
 assert.ok(gate({...r,applied:[127,128,47]},base.input.decor,applied));
 assert.ok(gate(r,{required:[127]},applied));
 assert.ok(gate(r,{locks:[{id:127}]},applied));
});
test('Варианты сохраняют отделку и меняют только форму с комплектом доборов и подъём',()=>{
 const original=structuredClone(base);
 const variants=menu(base,true);
 assert.equal(variants.length,6);
 assert.deepEqual(new Set(variants.map(p=>p.input.rise)),new Set([1,1.3,1.6]));
 assert.ok(variants.every(p=>p.input.gf84Vent && p.input.finish==='entry' && p.input.decor.items.includes(119)));
 assert.deepEqual(base,original);
 assert.ok(menu({...base,input:{...base.input,roof:'gable'}},false).every(p=>p.input.roof==='shed'));
});
test('Отказ и более высокий A не могут перебить исполненную просьбу',()=>{
 const t=(s,a,ok=true)=>({s,a,ok,fields:[]});
 assert.equal(select([t(0,100),t(50,100),t(100,50),t(100,100,false)]),2);
 assert.equal(select([t(0,100),t(50,100),t(50,100)]),1);
});
test('В Студии те же две поправки, пропуск модуля блокирует сборку',()=>{
 const html=readFileSync('/root/dev/gf40/outputs/final431/source/studio/index.html','utf8');
 const changed=adaptStudio(html);
 assert.ok(changed.includes("k==='gf84Vent'")&&changed.includes("k==='gf84Tint'"));
 for(const [k,flag] of [['roof21','gf84Vent'],['finishes','gf84Tint']]){
  const src=changed.split('"gf-'+k+'": "data:text/javascript;base64,')[1].split('"')[0];
  assert.ok(Buffer.from(src,'base64').toString().includes(flag));
 }
 assert.throws(()=>adaptStudio(html.replace('"gf-roof21"','"other"')));
});
