import {test} from 'node:test';
import assert from 'node:assert/strict';
import {count,causeGroups} from '../tools/hybrid/gf831/budget.mjs';
test('budget counts until success, distinguishes empty menus and failed probes',()=>{
 const old=[{ok:false,reason:'x'},{ok:false,reason:'x'},{ok:true}];
 const next=[{ok:false,reason:'y'},{ok:true}];
 const o={rule:[1,0],net:[0,1]};
 const d=count(old,[0,1,2],next,o);
 assert.deepEqual(d.attempts,{old:2,old4:3,net:4,rule:3});
 assert.equal(d.noSolution,false);
 assert.equal(d.causes.includes('x'),true);
 assert.equal(count([],[],[],{net:[],rule:[]}).noSolution,true);
 assert.throws(()=>count(old,[0,1,2],next,{...o,net:[0,0]}));
});
test('diagnostic counts overlapping constraints and groups explicit geometric failures',()=>{
 assert.deepEqual(causeGroups(['Отступ от угла','Слишком узкий простенок']),['geometry']);
 assert.deepEqual(causeGroups(['обзор; геометрия; лучи комнаты 1-4']).sort(),['geometry','privacy']);
 assert.deepEqual(causeGroups([]),['empty']);
});
