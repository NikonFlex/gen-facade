import test from 'node:test';
import assert from 'node:assert/strict';
import {checkWindows,diff,align} from '../tools/hybrid/fresh/roof-measure.mjs';

test('Одинаковые проёмы обязательны с точностью лучше миллиметра',()=>{
 const fixed=[[{kind:'window',u:2}]];
 checkWindows(fixed,structuredClone(fixed));
 assert.throws(()=>checkWindows(fixed,[[{kind:'window',u:2.001}]]),{code:'ERR_ASSERTION'});
});
test('Перенос между стенами, смена числа частей и потеря узла дома различаются',()=>{
 const a=(id,wall,count=1)=>({id,wall,count,status:'applied'});
 const d=diff([a(5,0),a(125,null),a(9,3)],[a(5,2),a(9,3,2),{id:125,wall:null,status:'skip',count:0}]);
 assert.deepEqual(d,{lost:['5@0','125@house'],gained:['5@2'],resized:['9@3'],idLost:[125],idGained:[]});
 assert.deepEqual(diff([],[]).lost,[]);
});
test('Единый масштаб сохраняет выступы и высшую точку двух фасадов',()=>{
 const pair=align(['<svg viewBox="-1 -9 12 10"/>','<svg viewBox="-2 -6 15 8"/>']);
 assert.deepEqual(pair,Array(2).fill('<svg viewBox="-2 -9 15 11"/>'));
});
