import test from 'node:test';
import assert from 'node:assert/strict';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import {shortlist,difference} from '../tools/hybrid/fresh/synth/shortlist.mjs';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};

const base={plan:'bar',deck:'none',seed:42};
const run=(input,options)=>shortlist(lib,input,geometryOnly,options);
test('D97 · площадь несовпадения по физическим стенам и высоте',()=>{
 const box=(u,b=1)=>({kind:'window',u,b,t:b+1,width:2});
 const row=(...openings)=>openings;
 assert.equal(difference([row()],[row()]),0);
 assert.equal(difference([row(box(2))],[row(box(3))]),2/3);
 assert.equal(difference([row(box(2))],[row(box(2,4))]),1);
 assert.equal(difference([row(box(2)),row()],[row(),row(box(2))]),1);
});
test('D97 · ближе к цели, затем разные окна, без дрейфа входа',()=>{
 const c=structuredClone(base),opts={varyProfile:true,glass:.14,tolerance:.12};
 const r=run(c,opts);
 assert.deepEqual(c,base);
 assert.equal(r.pool.length,12);
 assert.deepEqual(r,run(c,opts));
 assert.equal(r.selected.length,3);
 assert.equal(r.selected[0].loss,Math.min(...r.pool.filter(p=>!p.rejection).map(p=>p.loss)));
 for(const p of r.selected.slice(1))assert.ok(p.distance>=.15);
 for(const p of run({...base,profile:'narrow'}).pool)assert.equal(p.profile,'narrow');
});
test('D97 · запрет ослаблять задание, дубли fixed, пустая выдача',()=>{
 const fixed=geometryOnly(lib,base).walls.map(w=>w.openings);
 const r=run({...base,fixed},{varyProfile:true});
 assert.equal(r.selected.length,1);
 assert.deepEqual(r.selected[0].rows,fixed);
 assert.equal(run(base,{glass:1,tolerance:0}).selected.length,0);
 const bad=run({...base,width:100});
 assert.ok(bad.pool.every(p=>p.rejection));
 assert.equal(bad.selected.length,0);
 for(const x of [{glass:NaN},{seeds:0},{profile:true},{minDifference:-1},{varyProfile:1}])assert.throws(()=>run(base,x),/Отбор/);
});
test('D97b · дополнительное задание площади только при разрешении',()=>{
 const opts={glass:.12,adaptArea:true};
 const a=run(base,opts);
 assert.equal(a.pool.length,6);
 assert.ok(a.pool.slice(3).every(p=>p.target>opts.glass));
 const preset=run({...base,target:.17},opts);
 assert.equal(preset.pool.length,3);
 assert.ok(preset.pool.every(p=>p.target===.17));
 for(const p of a.selected){
  const copy=geometryOnly(lib,{...base,profile:p.profile,seed:p.seed,target:p.target});
  assert.deepEqual(copy.walls.map(w=>w.openings),p.rows);
 }
});
const mockLib={defaults:{seed:0,profile:'p',fixed:null},limits:{seed:[0,4]},profiles:{p:1},layout:{roomTolerance:.01}};
const win=u=>[{kind:'window',u,b:0,t:10,width:10}];
const input={profile:'p',fixed:null,seed:0};
const opts={glass:.5,tolerance:.02,minDifference:.15,seeds:3};

test('D97 · повторы одной геометрии не заполняют тройку',()=>{
 const build=()=>({metrics:{glassRatio:.5,windows:1,rooms:[]},walls:[{openings:win(50)}]});
 const {pool,selected}=shortlist(mockLib,input,build,opts);
 assert.equal(pool.length,3);
 assert.equal(selected.length,1);
 assert.equal(selected[0].seed,0);
 assert.ok(pool.slice(1).every(p=>p.reason==='Слишком похож'));
});

test('D97 · фильтр по комнатам и стеклу до отбора, равные расстояния',()=>{
 const glass=[.5,.9,.52,.52,.51];
 const us=[null,null,42,58,50];
 const build=(mockLib,s)=>({metrics:{glassRatio:glass[s.seed],windows:1,rooms:s.seed===0?[{error:1}]:[]},walls:[{openings:win(us[s.seed]??50)}]});
 const {pool,selected}=shortlist(mockLib,input,build,{...opts,seeds:5});
 assert.equal(pool.length,5);
 assert.equal(pool[0].rejection,'Стекло комнаты вне допуска');
 assert.equal(pool[1].rejection,'Стекло вне допуска');
 assert.deepEqual(selected.map(p=>p.seed),[4,2,3]);
 assert.ok(selected.every(p=>p.seed>=2));
});
