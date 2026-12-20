import test from 'node:test';
import assert from 'node:assert/strict';
import {base,details} from '../tools/hybrid/fresh/workshop.mjs';
import {geometry,world} from '../tools/hybrid/fresh/drawing.mjs';

const plan=()=>[...'SENW'].map(side=>({
 side,level:0,pitch:2.9,length:'SN'.includes(side)?10:6,edge:2.9,peak:'SN'.includes(side)?2.9:4.7,
 doors:side==='S'?[{offset:5,width:1,role:'door'}]:[],windows:[{offset:2,width:1.2}]
}));
const config={mode:'given',rule:'fixed',width:1.2,step:3};
const area=points=>Math.abs(points.reduce((sum,[x,y],i)=>{
 const [a,b]=points[(i+1)%points.length];
 return sum+x*b-y*a;
},0))/2;
test('Силуэт стены точно равен сумме непересекающихся участков и проёмов',()=>{
 const shape=geometry(details(base(plan(),config),'wide'),0);
 assert.equal(shape.ridge,4.7);
 for(const face of shape.faces){
  const solid=face.parts.filter(p=>p.kind==='wall').reduce((n,p)=>n+area(p.points),0);
  const gross=face.length*(face.edge+face.peak)/2;
  const gaps=face.gaps.reduce((s,w)=>s+(w.high-w.low)*w.width,0);
  assert.ok(Math.abs(gross-gaps-solid)<1e-8);
  assert.ok(face.parts.every(p=>area(p.points)>0));
 }
 assert.equal(shape.roof.length,2);
});
test('Развёртки идут по обходу наружного контура. Вальмы ориентированы вдоль длинной стороны',()=>{
 const rows=plan().map(r=>({...r,peak:r.edge,length:16-r.length}));
 const shape=geometry(details(base(rows,config),'bare'),1.8);
 assert.deepEqual(shape.faces.map(f=>world(shape,f.side,[0,0])),[[0,0,0],[6,0,0],[6,10,0],[0,10,0]]);
 assert.deepEqual(world(shape,'W',[2,1],.07),[.07,8,1]);
 assert.deepEqual(world(shape,'N',[2,1],.07),[4,9.93,1]);
 assert.equal(shape.roof.length,4);
 const ridge=shape.roof.flat().filter(p=>p[2]===shape.ridge);
 assert.deepEqual([...new Set(ridge.map(p=>p[0]))],[3]);
 assert.deepEqual([...new Set(ridge.map(p=>p[1]))].sort(),[3,7]);
});

test('Лист A3 и схема плана экспортируют все проёмы. Служебное выделение исключено из SVG',async()=>{
 const {sheet,diagram}=await import('../tools/hybrid/fresh/paper.mjs');
 const shape=geometry(details(base(plan(),config),'wide'),0);
 const configView={palette:'chalk',selected:'S1.1',name:'A & B',author:'Тест <дом>',mode:'given'};
 const image=sheet(shape,configView);
 assert.match(image,/width="420mm" height="297mm"/);
 assert.match(image,/A &amp; B/);
 assert.match(image,/Тест &lt;дом&gt;/);
 assert.equal((image.match(/data-window=/g)||[]).length,4);
 assert.ok(!image.includes('data-selected')&&!image.includes('undefined'));
 const floor=diagram(shape,configView,0);
 assert.equal((floor.match(/data-window=/g)||[]).length,4);
 assert.equal((floor.match(/data-selected=/g)||[]).length,1);
});

test('Повтор из JSON зависит от того же плана. Подмена готового результата не влияет на повтор',async()=>{
 const {capture,restore}=await import('../tools/hybrid/fresh/workshop_file.mjs');
 const source={key:'abc',hash:'a'.repeat(64),options:config};
 const record={changes:[{id:'W1.1',scope:'one',low:.4,high:2.55,fit:false}],profile:'wide',palette:'pine'};
 const item=capture(source,plan(),record);
 const current=restore(source,plan(),JSON.parse(JSON.stringify(item)));
 assert.deepEqual(current,record);
 assert.equal(item.rows[3].windows[0].high,2.55);
 item.rows[3].windows[0].high=3;
 assert.throws(()=>restore(source,plan(),item));
 item.rows[3].windows[0].high=2.55;
 item.hash='b'.repeat(64);
 assert.throws(()=>restore(source,plan(),item));
});

test('Поворот конька, вершина шатра, ошибка общего карниза',()=>{
 const rows=plan().map(r=>({...r,peak:'SN'.includes(r.side)?4.2:2.9}));
 const model=geometry(details(base(rows,config),'bare'),0);
 assert.ok(model.roof.flat().filter(p=>p[2]===4.2).every(p=>p[0]===5));
 const square=rows.map(r=>({...r,peak:r.edge,length:10}));
 const tent=geometry(details(base(square,config),'bare'),1.);
 assert.ok(tent.roof.every(v=>v.length===3));
 rows[2].edge=2.8;
 assert.throws(()=>geometry(details(base(rows,config),'bare'),0));
});
test('Восстановление принимает перестановку полей, проверяет содержимое команд',async()=>{
 const {capture,restore}=await import('../tools/hybrid/fresh/workshop_file.mjs');
 const source={key:'abc',hash:'a'.repeat(64),options:config};
 const record={changes:[],profile:'flat',palette:'pine'};
 const item=capture(source,plan(),record);
 const reversed=Object.fromEntries(Object.entries(item).reverse());
 assert.deepEqual(restore(source,plan(),reversed),record);
 item.record.truth=4;
 assert.throws(()=>restore(source,plan(),item));
});
test('Повтор многошаговой правки с верхнего этажа, подрезка и очистка профиля',async()=>{
 const {capture,restore,realize}=await import('../tools/hybrid/fresh/workshop_file.mjs');
 const source={key:'abc',hash:'a'.repeat(64),options:config};
 const changes=[
  {id:'W2.1',scope:'house',low:0,high:2.4,fit:false},
  {id:'N2.1',scope:'floor',low:.7,high:2.2,fit:false},
  {id:'E2.1',scope:'one',low:.55,high:4.5,fit:true},
  {id:'W1.1',scope:'row',low:.2,high:2.75,fit:false}
 ];
 const record={changes,profile:'wide',palette:'pine'};
 const rows=[...plan().map(r=>({...r,peak:r.edge})),...plan().map(r=>({...r,level:1,doors:[]}))];
 const item=capture(source,rows,record);
 const result=realize(rows,config,restore(source,rows,JSON.parse(JSON.stringify(item))));
 assert.equal(result.rows[0].windows[0].trim,'bare');
 assert.equal(result.rows[3].windows[0].trim,'wide');
 assert.equal(result.rows[4].windows[0].low,.7);
 assert.deepEqual(result.adjusted,['E2.1']);
 assert.equal(geometry(result,0).faces.length,8);
});

test('На развёртке обе ставни и обрамление лежат поверх всей стены',async()=>{
 const {elevation}=await import('../tools/hybrid/fresh/paper.mjs');
 const model=geometry(details(base(plan(),config),'wide'),0);
 for(const side of 'SENW'){
  const image=elevation(model,side,{palette:'chalk'});
  const wall=image.lastIndexOf('fill="#f7f0dd"');
  assert.ok(wall>=0);
  assert.ok(image.indexOf('fill="#416963"')>wall);
  assert.ok(image.indexOf('fill="#fcf7e9"')>wall);
 }
});
