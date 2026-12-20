import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import {analyse,union,match} from '../tools/hybrid/fresh/synth/linework.mjs';
const lib=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
test('37 · частичные наложения, наклон, пустой слой',()=>{
 const lines=union([[0,0,2,2],[4,4,1,1],[0,0,0,0]]);
 assert.deepEqual(lines,[[0,0,4,4]]);
 for(const a of [[],lines])assert.equal(analyse({a}).horizontalShare,null);
});
test('42 · взаимное перекрытие и фаза сетки с квадратными концами',()=>{
 const a=[[0,0,12,0]],b=[[10,0,2,0]];
 const r=analyse({a,b,c:[]});
 assert.equal(r.horizontal,12);
 assert.deepEqual(r.boxes.filter(x=>x.size===.2).map(x=>x.total),[124,61]);
 for(const x of r.boxes){
  assert.equal(x.delta.b,0);assert.equal(x.delta.c,0);
  assert.ok(x.delta.a>0&&x.delta.a<x.total);
 }
});
test('52 · три центра и шесть откосов, совпадающие оси этажей считаются один раз',()=>{
 const centres=[2,5.2,8.4],edges=centres.flatMap(x=>[x-.8,x+.8]);
 const profile=xs=>analyse({a:xs.map(x=>[x,0,x,2])}).x;
 assert.equal(match(profile(edges).peaks,centres).hits,0);
 const p=profile([...edges,...centres]);
 assert.equal(p.peaks.length,9);
 assert.equal(match(p.peaks,[...centres,2]).hits,3);
 assert.equal(match(p.peaks,edges).hits,6);
 assert.equal(match([1,1.05],[1]).hits,1);
});
test('Разбор не меняет окна, пропускает повтор этажа и пустые слои',()=>{
 const c={plan:'bar',floors:1,deck:'none',roles:['street','blank','garden','side'],grid:'thirds'};
 const h=geometryOnly(lib,c),g=geometryOnly(lib,{...c,lineStudy:{wall:1}});
 assert.deepEqual(h.walls,g.walls);
 assert.equal(g.metrics.lines.repeat,null);
 for(const box of g.metrics.lines.boxes)for(const k of ['openings','hatch','bars','decks'])assert.equal(box.delta[k],0);
 for(const lineStudy of [{wall:4},{wall:0,hide:['fake']},false])assert.throws(()=>geometryOnly(lib,{...c,lineStudy}),/Линии/);
});
import {layers} from '../tools/hybrid/fresh/synth/strokes.mjs';
const house=()=>geometryOnly(lib,{plan:'bar',deck:'none',texture:false,lineStudy:{wall:2}});
test('Повтор между несоседними пиками по высоте',()=>{
 const h=house();
 assert.ok(h.metrics.lines.repeat>=2);
});
test('Зона первого этажа без внешних кромок',()=>{
 const h=house(),w=h.walls[1];
 h.metrics.finishes={walls:[{}, {zones:[{points:[[0,0],[8,0],[8,3.2],[0,3.2]]}]}]};
 assert.deepEqual(layers(h,w,['hatch']).bands,[[8,3.2,0,3.2]]);
});
test('Узкая полоса возле окна без наличника сохраняет швы до самого откоса',()=>{
 const h=house(),w=h.walls[2],o=w.openings[0],x=o.u-o.width/2;
 h.c.texture=true;
 h.material={size:[1,1],svg:'<path d="M0 50H100"/>'};
 const lines=layers(h,w).hatch;
 assert.ok(lines.some(([a,y,b])=>y>o.b&&y<o.t&&Math.abs(b-x)<1e-8));
});
test('Разные отметки двух этажей, профиль и скрытые слои',()=>{
 const h=house(),fixed=h.walls.map(w=>w.openings);
 for(const o of fixed[2])if(o.b>3){o.b=4.75;o.t=5.57}
 const g=geometryOnly(lib,{...h.c,fixed,lineStudy:{wall:2,hide:['outline','base','frames','bars','trim']}});
 assert.equal(g.metrics.lines.repeat,0);
 assert.equal(g.metrics.lines.y.edges.hits,4);
});
