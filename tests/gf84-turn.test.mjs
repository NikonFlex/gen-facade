import {test} from 'node:test';
import assert from 'node:assert/strict';
import {checkPlane,patchSlope} from '../tools/hybrid/gf84/slope.mjs';
import {readFileSync} from 'node:fs';
test('Поворот меняет направление, сохраняя исходные отметки нижней и верхней кромки',()=>{
 const h={c:{roof:'shed',rise:1.6,width:8,depth:10,gf84Slope:'right'},pts:[[0,0],[8,0],[8,10],[0,10]],planes:[[-.2,0,4.6]]};
 assert.ok(checkPlane(h,3));
 assert.ok(!checkPlane({...h,planes:[[.2,0,3]]},3));
 assert.ok(!checkPlane({...h,planes:[[-.2,0,5]]},3));
 assert.ok(!checkPlane({...h,planes:[[-.2,.1,4.6]]},3));
 assert.ok(!checkPlane({...h,planes:[[-.2,0,4.6],[0,1,3]]},3));
});
test('Включение поворота ограничено односкатной крышей',()=>{
 const src=readFileSync('tools/hybrid/fresh/synth/core.mjs','utf8');
 assert.match(patchSlope(src),/gf84Slope/);
 assert.throws(()=>patchSlope(''));
});
test('Присоединение дополнительной пробы не затрагивает основной результат и ловит подмену победителя',async()=>{
 const {appendTurn}=await import('../tools/hybrid/gf84/show.mjs');
 const t={ok:true,hash:'old',s:50,a:100,fields:[]};
 const next={...t,s:100,hash:'new',issues:[],evidence:{}};
 const h={id:'a',picks:{tint:1},trials:[{...t,s:0},t]};
 const row={id:'a',trials:[t,next],pick:1};
 assert.throws(()=>appendTurn(structuredClone(h),{...row,pick:0}));
 appendTurn(h,row);
 assert.equal(h.picks.turn,2);
 assert.equal(h.picks.tint,1);
 assert.equal(h.trials[h.picks.turn].hash,'new');
});
test('Пропуск поворота объяснён отдельно от результата основного опыта',async()=>{
 const {appendTurn}=await import('../tools/hybrid/gf84/show.mjs');
 const t={ok:true,hash:'old',s:50,a:100,fields:[]};
 const h={id:'a',picks:{tint:0},trials:[t]};
 appendTurn(h,{id:'a',trials:[t],pick:0,skip:'Обязателен парапет'});
 assert.match(h.turnNote,/Обязателен парапет/);
 assert.equal(h.picks.turn,0);
 assert.deepEqual(h.trials,[t]);
});
