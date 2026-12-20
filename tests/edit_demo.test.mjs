import test from 'node:test';
import assert from 'node:assert/strict';
import {project,pointAt,matches} from '../tools/hybrid/fresh/edit_steps.mjs';
test('Граница попадания и фиксированный знаменатель',()=>{
 assert.equal(matches([.9,2.1],{low:.925,high:2.075},25),true);
 assert.equal(matches([.9,2.1],{low:.925,high:2.0749},25),false);
});
test('Лучший путь до бюджета может быть короче',()=>{
 assert.deepEqual(pointAt({0:{hits:1},2:{hits:4}},1),{hits:1});
 assert.deepEqual(pointAt({0:{hits:1},2:{hits:4}},2),{hits:4});
});
test('Необъявленная сетка не подменяется соседней',()=>{
 assert.throws(()=>project({trials:[]},{rule:'fixed',depth:4,step:50,tol:13}),/режим/);
});
test('Исключённый из подсчёта проём не получает отметку попадания',()=>{
 assert.equal(matches(null,{low:.9,high:2.1},25),null);
});
