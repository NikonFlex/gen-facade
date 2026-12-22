import test from 'node:test';
import assert from 'node:assert/strict';
import {build} from '../tools/hybrid/fresh/synth/trim21.mjs';
import {why} from '../tools/hybrid/gf820/why.mjs';

const none='Нет подходящего места или основания';

function scene(centres=[3]){
 const openings=centres.map(u=>({kind:'window',u,b:1,t:2.4,width:1,panes:2}));
 const wall={index:0,start:[0,0],end:[10,0],length:10,openings};
 return {c:{level:3},walls:[wall],decor:{parts:[]},platforms:[]};
}

test('existing detail keys use registry captions and one-based wall numbers',()=>{
 assert.equal(why(null,0,45,1,'Пересечение с gf21-43-0-0'),'Пересечение с деталью «Наклонные отливы» на стене 1');
 assert.match(why(null,0,45,1,'Пересечение с gf21-54-4-12'),/Цветочницы под окнами.*стене 5/);
 for(const s of ['Пересечение с gf21-999-0-0','Запрет','Пересечение с рамой или наличником 2.0'])
  assert.equal(why(null,0,45,1,s),s);
});

test('explain obstructions only after replay with a single factor removed',()=>{
 const h=scene();
 assert(build(h,h.walls[0],54).length);
 assert.equal(why(h,0,54,1,none),none);
 h.platforms.push({center:[3,.75,.1],size:[1,.5,.5]});
 const snapshot=structuredClone(h);
 assert.equal(build(h,h.walls[0],54).length,0);
 assert.match(why(h,0,54,1,none),/площадк/);
 assert.deepEqual(h,snapshot);
 h.walls.push({index:1,start:[3,-1],end:[3,0],length:1,openings:[]});
 assert.equal(why(h,0,54,1,none),none);
 h.platforms=[];
 assert.match(why(h,0,54,1,none),/стен.*2/);
});

test('distinguish overlapping shutters from a shortage of room even in isolation',()=>{
 const h=scene([3,4.7]);
 assert.equal(build(h,h.walls[0],45).length,0);
 assert.match(why(h,0,45,1,none),/соседних окон|друг с другом/);
 assert.equal(why(scene([.7]),0,45,1,none),none);
});

test('use the real casing support before diagnosing crowns',()=>{
 const h=scene();
 h.walls[0].openings[0].t=2.58;
 h.decor.parts=build(h,h.walls[0],38).map(p=>({...p,wall:0,id:38}));
 assert(build(h,h.walls[0],39).length);
 assert.equal(build(h,h.walls[0],39,{support:h.decor.parts}).length,0);
 assert.match(why(h,0,39,1,none),/наличник/);
});
