import {test} from 'node:test';
import assert from 'node:assert/strict';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import {geometryOnly,roofAt,sheet} from '../tools/hybrid/fresh/synth/core.mjs';
import {blockHit} from '../tools/hybrid/fresh/synth/shade.mjs';

const build=upper=>geometryOnly(lib,{plan:'bar',width:12,depth:9,floors:2,grade:0,deck:'none',roof:'flat',upper});
const h=build([[2,2],[15,2],[15,7],[2,7]]);
const up=[0,1,0],under=[13.5,1,-4.5],above=[.5,4,-4.5];

test('Луч снизу встречает консоль только после достижения перекрытия',()=>{
 assert.equal(blockHit(h,under,up),true);
 assert.equal(blockHit(h,under,up,h.c.level-1),false);
 assert.equal(blockHit(h,under,[0,-1,0]),false);
 assert.equal(blockHit(h,under,[1,1,0]),false);
 assert.equal(blockHit(h,under,[.5,1,0]),true);
});

test('Над уступом свободно до стены второго этажа',()=>{
 assert.equal(blockHit(h,above,up),false);
 assert.equal(blockHit(h,above,[0,-1,0]),true);
 assert.equal(blockHit(h,above,[1,0,0],1.4),false);
 assert.equal(blockHit(h,above,[1,0,0],1.6),true);
});

test('Высота покрытия учитывает контур уступа, консоли и границу верха',()=>{
 assert.equal(roofAt(h,.5,4.5),h.c.level);
 assert.equal(roofAt(h,13.5,4.5),h.eaves);
 assert.equal(roofAt(h,2,4.5),h.eaves);
 assert.equal(roofAt(h,14,1),null);
 assert.equal(roofAt(h.planes,14,1),h.eaves);
});

test('Отрицательный front оставляет второй план внутри листа до первой развёртки',()=>{
 const house=build([[2,-3],[15,-3],[15,7],[2,7]]);
 assert.equal(house.extent.front,-3);
 house.colors={main:'#eee',trim:'#aaa',roof:'#333',plinth:'#999',glass:'#666',door:'#345'};
 house.material={};
 const svg=sheet(house);
 const [,width,height]=svg.match(/viewBox="0 0 ([\d.]+) ([\d.]+)"/).map(Number);
 const [,tx,ty]=svg.match(/data-plan26="2" transform="translate\(([^ ]+) ([^)]+)\) scale\(1 -1\)"/).map(Number);
 const title=Number(svg.match(/<text x=".5" y="([^"]+)"[^>]*>Этаж 1 · Стена 1 ·/)[1]);
 for(const [x,z] of house.storeys[1].pts){
  assert.ok(tx+x>0&&tx+x<width);
  assert.ok(ty-z>0&&ty-z<height&&ty-z<title-.32);
 }
});
