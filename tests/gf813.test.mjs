import test from 'node:test';
import assert from 'node:assert/strict';
import {lines,variants,atlas} from '../tools/hybrid/gf813/render.mjs';

const win=u=>({kind:'window',u,b:.8,t:2.3,width:1.2});
const input={level:3,fixed:[[win(6),{...win(4),kind:'entry'},win(2),win(10),{...win(7),b:3.8,t:5.3}]]};
test('one whole ordered storey without doors or upper floor',()=>{
 assert.deepEqual(lines(input),[{w:0,floor:1,ids:[2,0,3]}]);
 assert.equal(lines({...input,fixed:[input.fixed[0].slice(0,3)]}).length,0);
});
test('shift the middle or the whole row without touching other openings',()=>{
 const rows=variants(input,lines(input)[0],true);
 for(const [name,positions] of [['move10',[2,6.1,10]],['row10',[2.1,6.1,10.1]]]){
  const xs=rows.find(v=>v.name===name).input.fixed[0];
  assert.deepEqual([2,0,3].map(i=>xs[i].u),positions);
  for(const i of [1,4])assert.deepEqual(xs[i],input.fixed[0][i]);
 }
 assert.equal(input.fixed[0][0].u,6);
});
test('two 48 px patches per source opening, no text labels',()=>{
 const svg=atlas('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><rect width="1" height="1"/></svg>',[win(2),win(6),win(10)]);
 assert.match(svg,/width="288" height="48"/);
 assert.equal(svg.match(/<use /g).length,6);
});

test('rhythm never overrides the other composition rules',async()=>{
 const {otherRules}=await import('../tools/hybrid/gf813/gallery.mjs');
 assert.deepEqual(otherRules([{rule:'шаг осей'},{rule:'простенки'},{rule:'вертикаль'},{rule:'симметрия'},{rule:'симметрия'}]),['вертикаль','симметрия']);
});

test('only changed window rows enter the transfer experiment',async()=>{
 const {changed}=await import('../tools/hybrid/gf813/transfer.mjs');
 const after=structuredClone(input);
 after.fixed[0][4].width+=.1;
 assert.equal(changed(input,after,lines(input)[0]),false);
 after.fixed[0][0].width+=.1;
 assert.equal(changed(input,after,lines(input)[0]),true);
});

test('requested travel is checked at both edges before visual inference',async()=>{
 const {travel}=await import('../tools/hybrid/gf813/scope.mjs');
 const after=structuredClone(input);
 after.fixed[0][0].u+=.25;
 after.fixed[0][0].width+=.1;
 assert.equal(travel(input,after,lines(input)[0]),30);
 after.fixed[0][0].width+=.1;
 assert.equal(travel(input,after,lines(input)[0]),35);
});

test('both facades retain the original axis as a visual reference',async()=>{
 const {guides}=await import('../tools/hybrid/gf813/gallery.mjs');
 const svg=guides([[100,240],[310,390]],6);
 assert.match(svg,/x1="1.7"/);
 assert.match(svg,/x1="3.5"/);
 assert.equal(svg.match(/stroke-dasharray/g).length,2);
});
