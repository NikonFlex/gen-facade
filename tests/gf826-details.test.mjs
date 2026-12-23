import test from 'node:test';
import assert from 'node:assert/strict';
import {diagnose} from '../tools/hybrid/gf826/details.mjs';

test('report changed details per opening and identify worse geometry only',()=>{
 const part={id:57,wall:0,opening:1};
 const from={decor:{parts:[part]},corner:[4,4],pier:[3,4],aspect:[2,4]};
 const to={decor:{parts:[]},corner:[3,4],pier:[3,4],aspect:[3,4]};
 const diff=diagnose(from,to,'Изменился состав прежнего декора');
 assert.deepEqual(diff.lost.map(p=>[p.code,p.wall,p.opening]),[[57,1,2]]);
 assert.throws(()=>diagnose(from,from,'Изменился состав прежнего декора'));
 assert.deepEqual(diagnose(from,to,'обзор; геометрия',h=>h).geometry,['Углы']);
 assert.throws(()=>diagnose(from,from,'геометрия',h=>h));
});
