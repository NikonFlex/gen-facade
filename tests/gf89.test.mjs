import {test} from 'node:test';
import assert from 'node:assert/strict';
import {reserve} from '../tools/hybrid/gf89/scan.mjs';
test('GF89 excludes previous outlines including duplicates within reserve',()=>{
 const rows=reserve();
 assert.ok(rows.length>0 && rows.length<=30);
 assert.equal(rows.length,new Set(rows.map(x=>x.key)).size);
 assert.ok(rows.every(x=>x.house.card.seed>=491000 && x.widths.length===x.project.input.fixed.length));
 assert.equal(reserve(new Set(rows.map(x=>x.key))).length,0);
});
import {faults,report} from '../tools/hybrid/gf89/detail.mjs';
const win=(u,width)=>({kind:'window',u,width,b:.8,t:2});
const measure=xs=>faults([xs],{walls:[{length:6,margins:[.45,.45]}],c:{level:3},r:{lintel:.34,pier:.38}});
test('Inherited corner is not the reason for a new short pier',()=>{
 const old=measure([win(.95,1),win(2.5,1)]);
 const next=measure([win(.95,1),win(2.5,1.2)]);
 const notes=report(old,next,'геометрия; applied');
 assert.equal(notes.length,1);
 assert.deepEqual(notes[0].openings,[1,2]);
 assert.equal(notes[0].rule,'pier');
 assert.equal(notes[0].shortCm,5);
 assert.equal(notes[0].wall,1);
 assert.equal(report(old,next,'свет').length,0);
 assert.throws(()=>report(old,old,'геометрия'));
});
test('Window height, lintel and tolerance are measured separately',()=>{
 const old=measure([win(2,1)]);
 const high=measure([{...win(2,.6),t:2.7}]);
 assert.equal(report(old,high,'геометрия')[0].shortCm,23.2);
 assert.equal(report(old,high,'Проём пересекает перекрытие или карниз')[0].shortCm,4);
 assert.equal(measure([win(1.02-1e-8,1)]).length,0);
});
import {describe,totals} from '../tools/hybrid/gf89/report.mjs';
test('Reader shows actual bound and counts only achieved requests',()=>{
 const line=describe({rule:'aspect',mode:'tall',wall:4,floor:1,openings:[1],actualCm:260,limitCm:236.3,shortCm:23.7});
 for(const str of ['260','236,3','23,7'])assert.ok(line.includes(str));
 const r={s:100,a:80,refused:2,repeats:1};
 assert.deepEqual(totals([r,{...r,s:30}]),[65,80,1,4,2]);
});
