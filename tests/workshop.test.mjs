import test from 'node:test';
import assert from 'node:assert/strict';
import {base,edit,replay,fit,scope,details,cap} from '../tools/hybrid/fresh/workshop.mjs';

const options={mode:'given',rule:'fixed',step:3,width:1.2};
const makeRow=(side,level)=>({side,level,pitch:2.9,length:9,edge:2.9,peak:2.9,
 doors:[],windows:[{offset:1.5,width:1.2},{offset:6,width:1.5}]});
const plan=()=>[0,1].flatMap(level=>[...'SENW'].map(side=>makeRow(side,level)));
const sample=(scope='house',fit=false)=>({id:'S1.1',scope,fit,low:.65,high:2.6});
const cells=rows=>rows.flatMap(r=>r.windows.map(w=>[r.side,r.level,w.offset,w.width]));
test('Исходные оси не двигаются при четырёх областях изменения',()=>{
 const rows=plan(), initial=base(rows,options);
 for(const [key,n] of Object.entries({one:1,row:2,floor:8,house:16})){
  const request=sample(key);
  const a=edit(initial,request);
  assert.equal(scope(initial,request).length,n);
  assert.equal(a.changed.length,n);
  assert.deepEqual(cells(a.rows),cells(rows));
  assert.deepEqual(replay(rows,options,[request]),a);
  assert.ok(a.rows.flatMap(r=>r.windows).every(w=>w.low===.65||w.low===.9));
 }
 assert.deepEqual(rows,plan());
 assert.equal(initial.rows[0].windows[0].low,.9);
});
test('Конфликт одного окна отменяет всю групповую правку до явного согласия на привязку',()=>{
 const rows=plan();
 Object.assign(rows[5],{edge:2,peak:3.5});
 const initial=base(rows,options), denied=edit(initial,sample());
 assert.deepEqual(denied.rows,initial.rows);
 assert.deepEqual(denied.refused.map(v=>v.id),['E2.1']);
 assert.equal(denied.changed.length,0);
 assert.throws(()=>replay(rows,options,[sample()]));
 const ok=edit(initial,sample('house',true));
 assert.equal(ok.adjusted.length,1);
 assert.ok(Math.abs(ok.rows[5].windows[0].high-2.3)<1e-10);
 assert.deepEqual(cells(ok.rows),cells(rows));
});
test('Проекция сохраняет минимальную высоту и отказывает при нехватке места',()=>{
 assert.deepEqual(fit(0,1,.2),null);
 assert.deepEqual(fit(-.2,3,2.4),[0,2.4]);
 const [a,b]=fit(1.81,1.91,2.8);
 assert.ok(Math.abs(a-1.71)<1e-10&&Math.abs(b-2.01)<1e-10);
 assert.throws(()=>edit(base(plan(),options),{...sample(),low:Infinity}));
 assert.throws(()=>edit(base(plan(),options),{...sample(),high:.4}));
 assert.throws(()=>edit(base(plan(),options),{...sample(),id:'W2.333'}));
});
test('Свободное предложение учитывает двери, скат, не содержит исходной разметки',()=>{
 const rows=plan(), opt={...options,mode:'blind'};
 assert.throws(()=>base(rows,opt));
 rows.forEach(r=>r.windows=[]);
 rows[0].doors=[{offset:4.5,width:1,role:'door'}];
 Object.assign(rows[4],{edge:.5,peak:.5});
 const x=base(rows,opt);
 assert.deepEqual(x.rows[0].windows.map(w=>w.offset),[2,7]);
 assert.equal(x.rows[4].windows.length,0);
 assert.equal(x.skips.length,3);
 assert.ok(x.skips.every(w=>w.reason==='roof'));
 assert.throws(()=>base(rows,{...opt,step:0}));
});
test('Нельзя тайно подмешать высоты окон, ширину двери с отрицательным знаком, дубли и пересечения',()=>{
 const rows=plan();
 for(const modify of [
  r=>r.windows[1].height=2,r=>r.windows[1].offset=1.6,r=>r.doors=[{offset:1,width:-1,role:'door'}],
  r=>r.windows[1].width=NaN,r=>r.windows[0].offset=.1,r=>r.level=2,r=>r.side='W',
  r=>r.doors=[{offset:1,width:1,role:'door'}]
 ]){
  const copy=structuredClone(rows);modify(copy[0]);
  assert.throws(()=>base(copy,options));
 }
 assert.throws(()=>base(rows.slice(1),options));
});
test('Оформление ценой замены, без удаления окон. При равенстве проверяются альтернативы',()=>{
 const rows=plan();
 rows[0].windows=[{offset:2,width:1.2},{offset:3.55,width:1.2}];
 rows[1].doors=[{offset:3,width:1.4,role:'door'}];
 rows[1].windows[0].offset=1.68;
 const before=base(rows,options);
 const shown=details(before,'wide');
 assert.deepEqual(cells(shown.rows),cells(rows));
 assert.deepEqual(shown.rows[0].windows.map(w=>w.trim),['flat','flat']);
 assert.equal(shown.rows[1].windows[0].trim,'bare');
 assert.equal(shown.rows[2].windows[0].trim,'wide');
 assert.equal(shown.replaced.length,3);
 assert.equal(cap(shown.rows[1],shown.rows[1].windows[0]),2.9);
 assert.equal(details(before,'bare').replaced.length,0);
});
test('При повторном редактировании оформление пересобирается и прежние коррекции сохраняются',()=>{
 const initial=details(base(plan(),options),'wide');
 const update=edit(initial,{...sample('one'),low:.05});
 assert.equal(update.rows[0].windows[0].trim,'bare');
 assert.equal(update.rows[0].windows[0].why,'floor');
 assert.deepEqual(update.replaced,['S1.1']);
 const aligned=edit(update,{...sample('one',true),high:3.1});
 const failed=edit(aligned,{...sample('row'),high:3.2});
 assert.deepEqual(failed.rows,aligned.rows);
 assert.deepEqual(failed.adjusted,aligned.adjusted);
});
test('Полуцелое отношение 2,5 соответствует трём окнам как floor(v+.5) в F3',()=>{
 const input=plan().map(r=>({...r,windows:[],length:7.5}));
 assert.ok(base(input,{...options,mode:'blind'}).rows.every(r=>r.windows.length===3));
});
test('Допуск у угла стены согласован с толщиной в 3D',()=>{
 const rows=plan();
 rows[2].windows[0].offset=.65;
 assert.throws(()=>base(rows,options));
 const blind=rows.map(r=>({...r,length:6,windows:[]}));
 const state=base(blind,{...options,mode:'blind',step:2,width:1.9});
 assert.equal(state.rows[0].windows.length,1);
 assert.equal(state.skips.filter(w=>w.reason==='corner').length,16);
});
