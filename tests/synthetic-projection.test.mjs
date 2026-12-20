import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import {projection} from '../tools/hybrid/fresh/synth/projection.mjs';

const lib=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
const make=options=>geometryOnly(lib,options);
const close=(actual,expected,tolerance=1e-7)=>assert.ok(Math.abs(actual-expected)<tolerance,actual+' vs '+expected);
function checkAdjacent(pair){
 assert.equal(pair.sameSide,true);assert.equal(pair.relationship,'same-side');
 assert.equal(pair.plan.overlap,false);assert.equal(pair.plan.area,0);
 close(pair.plan.distance,0);assert.equal(pair.plan.touch,true);assert.equal(pair.plan.adjacent,true);
 assert.deepEqual(pair.vertical,{overlap:true,from:3.04,to:4.24,height:4.24-3.04,relation:'overlap'});
 assert.equal(pair.configuration,'adjacent');
}
const only=h=>{
 const report=projection(h);
 assert.equal(report.pairs.length,report.protrusions.length*report.balconies.length);
 return report;
};

// Independent hand-made h: only the fields projection is allowed to read.
const rectangle=(x0,y0,x1,y1)=>[[x0,y0],[x1,y0],[x1,y1],[x0,y1]];
const manual=(blocks,decks)=>({
 c:{plan:'bar',points:null,recess:null,floors:3,level:3.2,width:12,depth:8},
 r:{slab:.16,rail:1.04},
 pts:[[0,0],[12,0],[12,8],[0,8]],
 planes:[[0,0,9.6]],
 blocks,
 decks
});
const wing=(pts,planes=[[0,0,4]],over={})=>({id:1,wall:2,floors:1,walls:[4,5,6],pts,planes,...over});
const deck=(pts,over={})=>({id:1,wall:2,floor:2,base:3.2,...over,pts});

test('Контракт · крыло, балкон на дальней стене, этажи, стороны, высоты и допуск',()=>{
 const h=make({plan:'bar',floors:3,width:12,depth:8,deck:'none',
  wings:[{wall:2,from:1,to:7,depth:4,floors:2,roof:'gable',rise:1.5}]});
 const before=JSON.stringify(h);
 const report=only(h);
 assert.equal(JSON.stringify(h),before);
 assert.equal(report.adjacencyTolerance,.05);
 assert.equal(report.balconies.length,0);
 assert.equal(report.protrusions.length,1);
 const p=report.protrusions[0];
 assert.equal(p.id,'wing-1');assert.equal(p.kind,'wing');assert.equal(p.block,1);
 assert.deepEqual(p.floors,[1,2]);
 assert.deepEqual(p.walls,[4,5,6]);
 assert.deepEqual(p.host,[2]);
 assert.deepEqual(p.polygon,h.blocks[0].pts);
 close(p.area,24);
 assert.deepEqual(p.vertical,{bottom:0,top:7.9});
 assert.equal(p.nearest,null);
 assert.equal(report.summary.nearest,null);
 assert.deepEqual(report.summary.configurations,{overlap:0,adjacent:0,'same-side':0,'different-sides':0});
 assert.deepEqual(report.summary.relationships,{sameSide:0,differentSides:0});
});

test('Балкон на стене крыла · касание в плане, тот же этаж и вертикальное наложение',()=>{
 const wingSpec={wall:2,from:1,to:7,depth:4,floors:2,roof:'gable',rise:1.5};
 const far=make({plan:'bar',floors:3,width:12,depth:8,deck:'none',wings:[wingSpec],
  decks:[{wall:5,floor:2,u:3,span:3,projection:2,cover:false}]});
 const report=only(far);
 assert.equal(report.balconies.length,1);
 const b=report.balconies[0],pair=report.pairs[0];
 assert.equal(b.id,far.decks[1].id);assert.equal(b.deck,far.decks[1].id);
 assert.equal(b.wall,5);assert.equal(b.floor,2);
 assert.deepEqual(b.polygon,far.decks[1].pts);
 close(b.area,6);
 assert.deepEqual(b.vertical,{bottom:3.2,top:4.24,slab:[3.04,3.2]});
 assert.equal(pair.protrusion,'wing-1');assert.equal(pair.balcony,b.id);
 assert.deepEqual(pair.floors,[2]);
 assert.deepEqual(pair.sides,[4,5,6]);
 checkAdjacent(pair);
 assert.equal('wraps' in pair,false);
 assert.equal(report.summary.configurations.adjacent,1);
 assert.equal(report.summary.relationships.sameSide,1);
 close(report.summary.nearest.distance,0);
 const side=make({plan:'bar',floors:3,width:12,depth:8,deck:'none',wings:[wingSpec],
  decks:[{wall:4,floor:2,u:2,span:3,projection:2,cover:false}]});
 const sidePair=only(side).pairs[0];
 assert.equal(sidePair.configuration,'adjacent');
 assert.deepEqual(sidePair.sides,[4,5,6]);
 assert.deepEqual(sidePair.floors,[2]);
 assert.equal(sidePair.sameSide,true);
});

test('Отрицательные кейсы · разные стороны, плоская крыша, отсутствие балконов и выступов',()=>{
 const wingSpec={wall:2,from:1,to:7,depth:4,floors:1,roof:'flat',rise:0};
 const h=make({plan:'bar',floors:3,width:12,depth:8,deck:'none',wings:[wingSpec],
  decks:[{wall:0,floor:2,u:10.4,span:2.4,projection:2,cover:false}]});
 const report=only(h);
 const {protrusions:[p],balconies:[b],pairs:[pair]}=report;
 close(p.vertical.top,3.2);
 close(b.vertical.bottom,3.2);close(b.vertical.top,4.24);
 assert.deepEqual(pair.floors,[]);
 assert.deepEqual(pair.sides,[0,4,5,6]);
 assert.equal(pair.sameSide,false);assert.equal(pair.relationship,'different-sides');
 assert.equal(pair.plan.overlap,false);assert.equal(pair.plan.touch,false);assert.equal(pair.plan.adjacent,false);
 assert.equal(pair.plan.area,0);
 close(pair.plan.distance,8);
 assert.deepEqual(pair.vertical,{overlap:true,from:3.04,to:3.2,height:3.2-3.04,relation:'overlap'});
 assert.equal(pair.configuration,'different-sides');
 assert.equal(report.summary.configurations['different-sides'],1);
 assert.equal(report.summary.relationships.differentSides,1);
 close(report.summary.nearest.distance,8);
 // Нет балконов: ближайшее расстояние отсутствует, а не равно нулю.
 const bare=only(make({plan:'bar',floors:3,width:12,depth:8,deck:'none',wings:[wingSpec]}));
 assert.equal(bare.balconies.length,0);assert.equal(bare.pairs.length,0);
 assert.equal(bare.protrusions[0].nearest,null);
 assert.equal(bare.summary.nearest,null);
 // Нет выступов: исходный балкон есть, но расстояние до выступа отсутствует.
 const plain=only(make({plan:'bar',floors:2,width:12,depth:8,deck:'balcony'}));
 assert.equal(plain.protrusions.length,0);
 assert.equal(plain.balconies.length,1);
 assert.equal(plain.balconies[0].wall,0);assert.equal(plain.balconies[0].floor,2);
 assert.equal(plain.pairs.length,0);
 assert.equal(plain.balconies[0].nearest,null);
 assert.equal(plain.summary.nearest,null);
});

test('Вертикальное наложение считается по фактической кровле, а не только по этажам',()=>{
 for(const [roof,rise,top] of [['flat',0,3.2],['gable',1.5,4.7]]){
  const h=make({plan:'bar',floors:3,width:12,depth:8,deck:'none',
   wings:[{wall:2,from:1,to:7,depth:4,floors:1,roof,rise}],
   decks:[{wall:2,floor:2,u:9.5,span:3,projection:2,cover:false}]});
  const report=only(h),pair=report.pairs[0];
  close(report.protrusions[0].vertical.top,top);
  assert.equal(pair.sameSide,true);assert.equal(pair.relationship,'same-side');
  assert.deepEqual(pair.floors,[]);
  close(pair.plan.distance,1);
  assert.equal(pair.plan.adjacent,false);assert.equal(pair.plan.overlap,false);
  assert.equal(pair.configuration,'same-side');
  if(roof==='gable'){
   assert.deepEqual(pair.vertical,{overlap:true,from:3.04,to:4.24,height:4.24-3.04,relation:'overlap'});
  }else{
   assert.deepEqual(pair.vertical,{overlap:true,from:3.04,to:3.2,height:3.2-3.04,relation:'overlap'});
  }
 }
});

test('Эркер стандартного bay · реальный многоугольник, стены 3–5, соседство и зазор',()=>{
 const bay=h=>h.pts.slice(3,7);
 const base={plan:'bay',deck:'none',floors:2,width:14,depth:10,roof:'flat'};
 const h=make({...base,decks:[{wall:3,floor:2,u:1.4,span:2,projection:2,cover:false}]});
 const report=only(h);
 const p=report.protrusions[0],b=report.balconies[0],pair=report.pairs[0];
 assert.equal(report.protrusions.length,1);
 assert.equal(p.id,'bay');assert.equal(p.kind,'bay');assert.equal(p.block,null);
 assert.deepEqual(p.floors,[1,2]);
 assert.deepEqual(p.walls,[3,4,5]);
 assert.deepEqual(p.host,[2,6]);
 assert.deepEqual(p.polygon,bay(h));
 close(p.area,13.328);
 assert.deepEqual(p.vertical,{bottom:0,top:6.4});
 assert.equal(b.wall,3);assert.deepEqual(b.polygon,h.decks[1].pts);
 assert.deepEqual(pair.floors,[2]);
 assert.deepEqual(pair.sides,[3,4,5]);
 checkAdjacent(pair);
 // Балкон на заднем простенке 2: та же сторона, но не сосед в пределах допуска.
 const near=only(make({...base,decks:[{wall:2,floor:2,u:1.7,span:2.4,projection:2,cover:false}]}));
 const nearPair=near.pairs[0];
 close(nearPair.plan.distance,.88);
 assert.equal(nearPair.plan.adjacent,false);assert.equal(nearPair.plan.overlap,false);
 assert.equal(nearPair.sameSide,true);assert.equal(nearPair.relationship,'same-side');
 assert.equal(nearPair.configuration,'same-side');
 assert.deepEqual(nearPair.sides,[2,3,4,5]);
 // Балкон на передней стене: другая сторона и большое расстояние.
 const far=only(make({...base,decks:[{wall:0,floor:2,u:2.5,span:2.4,projection:2,cover:false}]}));
 const farPair=far.pairs[0];
 assert.ok(farPair.plan.distance>5);
 assert.equal(farPair.plan.adjacent,false);
 assert.equal(farPair.sameSide,false);assert.equal(farPair.relationship,'different-sides');
 assert.equal(farPair.configuration,'different-sides');
 // Произвольный прямоугольный контур при plan:'bay' — не эркер.
 const custom=only(make({plan:'bay',points:[[0,0],[1,0],[1,1],[0,1]],deck:'none',floors:2,width:12,depth:8}));
 assert.equal(custom.protrusions.length,0);
});

test('Эркер и крыло одновременно · пары независимы, этажи и высоты не смешиваются',()=>{
 const h=make({plan:'bay',deck:'none',floors:2,width:14,depth:10,roof:'flat',
  wings:[{wall:1,from:1.5,to:6.5,depth:3,floors:1,roof:'gable',rise:1.2}],
  decks:[{wall:4,floor:2,u:1.54,span:2,projection:2,cover:false}]});
 const report=only(h);
 assert.deepEqual(report.protrusions.map(p=>p.id),['wing-1','bay']);
 assert.equal(report.pairs.length,2);
 close(report.protrusions[0].vertical.top,4.4);
 close(report.protrusions[1].vertical.top,6.4);
 const wingPair=report.pairs.find(p=>p.protrusion==='wing-1');
 const bayPair=report.pairs.find(p=>p.protrusion==='bay');
 assert.deepEqual(wingPair.floors,[]);
 assert.deepEqual(wingPair.sides,[4,8,9,10]);
 assert.equal(wingPair.sameSide,false);assert.equal(wingPair.relationship,'different-sides');
 assert.equal(wingPair.plan.adjacent,false);assert.equal(wingPair.plan.overlap,false);
 close(wingPair.plan.distance,Math.sqrt(48.25));
 assert.deepEqual(wingPair.vertical,{overlap:true,from:3.04,to:4.24,height:4.24-3.04,relation:'overlap'});
 assert.equal(wingPair.configuration,'different-sides');
 assert.deepEqual(bayPair.floors,[2]);
 assert.equal(bayPair.sameSide,true);assert.equal(bayPair.relationship,'same-side');
 close(bayPair.plan.distance,0);assert.equal(bayPair.plan.adjacent,true);
 assert.equal(bayPair.configuration,'adjacent');
 assert.equal(report.summary.configurations.adjacent,1);
 assert.equal(report.summary.configurations['different-sides'],1);
});

test('Косой план cut · пересечение и расстояние по повёрнутым многоугольникам',()=>{
 const h=make({plan:'cut',deck:'none',floors:3,width:12,depth:8,
  wings:[{wall:2,from:.6,to:3.3,depth:3,floors:2,roof:'flat',rise:0}],
  decks:[{wall:4,floor:2,u:1.57,span:2.2,projection:2,cover:false}]});
 const report=only(h),p=report.protrusions[0],b=report.balconies[0],pair=report.pairs[0];
 assert.deepEqual(p.polygon,h.blocks[0].pts);
 assert.deepEqual(b.polygon,h.decks[1].pts);
 close(p.area,8.1);
 close(b.area,4.4);
 assert.deepEqual(p.floors,[1,2]);
 assert.deepEqual(p.walls,[6,7,8]);assert.deepEqual(p.host,[2]);
 assert.deepEqual(b.vertical,{bottom:3.2,top:4.24,slab:[3.04,3.2]});
 close(pair.plan.distance,7.730971155909986,1e-6);
 assert.equal(pair.plan.overlap,false);assert.equal(pair.plan.area,0);
 assert.equal(pair.plan.touch,false);assert.equal(pair.plan.adjacent,false);
 assert.deepEqual(pair.floors,[2]);
 assert.deepEqual(pair.sides,[4,6,7,8]);
 assert.equal(pair.sameSide,false);assert.equal(pair.relationship,'different-sides');
 assert.equal(pair.configuration,'different-sides');
 assert.deepEqual(pair.vertical,{overlap:true,from:3.04,to:4.24,height:4.24-3.04,relation:'overlap'});
});

test('Ручные фикстуры · наложение, касание на разных сторонах, порог соседства, косые контуры',()=>{
 // Балкон второго этажа нависает над одноэтажным крылом: пересечение площадью 4 м².
 const over=only(manual(
  [wing(rectangle(7,8,11,11),[[0,0,4]])],
  [deck(rectangle(8,8,10,10))]));
 const overPair=over.pairs[0];
 assert.equal(overPair.plan.overlap,true);close(overPair.plan.area,4);
 assert.equal(overPair.plan.touch,true);assert.equal(overPair.plan.adjacent,true);
 assert.equal(overPair.plan.distance,0);
 assert.deepEqual(overPair.floors,[]);
 assert.equal(overPair.vertical.overlap,true);close(overPair.vertical.from,3.04);close(overPair.vertical.to,4);
 close(overPair.vertical.height,.96);assert.equal(overPair.vertical.relation,'overlap');
 assert.equal(overPair.sameSide,true);assert.equal(overPair.relationship,'same-side');
 assert.equal(overPair.configuration,'overlap');
 assert.equal(over.summary.configurations.overlap,1);
 // Разные стороны, но угол балкона касается угла крыла: соседство доказано, огибание — нет.
 const corner=only(manual(
  [wing(rectangle(7,8,12,11),[[0,0,4]])],
  [deck([[12,6],[14,6],[14,8],[12,8]],{wall:1})]));
 const cornerPair=corner.pairs[0];
 assert.equal(cornerPair.plan.overlap,false);assert.equal(cornerPair.plan.area,0);
 close(cornerPair.plan.distance,0);assert.equal(cornerPair.plan.touch,true);assert.equal(cornerPair.plan.adjacent,true);
 assert.equal(cornerPair.sameSide,false);assert.equal(cornerPair.relationship,'different-sides');
 assert.equal(cornerPair.configuration,'adjacent');
 assert.equal('wraps' in cornerPair,false);
 assert.ok(!['overlap','wrap','wrapping'].includes(cornerPair.configuration));
 // Порог соседства: 0,03 м — сосед, 0,10 м — уже нет.
 for(const [gap,adjacent,config] of [[.03,true,'adjacent'],[.1,false,'different-sides']]){
  const r=only(manual(
   [wing(rectangle(7,8,12-gap,11),[[0,0,4]])],
   [deck([[12,6],[14,6],[14,8],[12,8]],{wall:1})]));
  const pair=r.pairs[0];
  close(pair.plan.distance,gap);
  assert.equal(pair.plan.adjacent,adjacent);
  assert.equal(pair.plan.overlap,false);
  assert.equal(pair.relationship,'different-sides');
  assert.equal(pair.configuration,config);
 }
 // Косой (ромб) выступ: габаритные прямоугольники пересекаются, но многоугольники — нет.
 const rhombus=only(manual(
  [wing([[10,8.5],[11.5,10],[10,11.5],[8.5,10]],[[0,0,3.2]])],
  [deck(rectangle(11.2,11.2,13.2,13.2),{wall:0})]));
 const rhombusPair=rhombus.pairs[0];
 close(rhombusPair.plan.distance,.9/Math.sqrt(2));
 assert.equal(rhombusPair.plan.overlap,false);assert.equal(rhombusPair.plan.area,0);
 assert.equal(rhombusPair.plan.adjacent,false);assert.equal(rhombusPair.plan.touch,false);
 assert.equal(rhombusPair.vertical.overlap,true);
 assert.equal(rhombusPair.configuration,'different-sides');
});

test('Веранды и террасы исключаются из балконов',()=>{
 const veranda=only(make(lib.verandaExample));
 assert.equal(veranda.balconies.length,0);
 assert.equal(veranda.pairs.length,0);
 assert.equal(veranda.summary.nearest,null);
 // Верхняя веранда (across) и нижняя терраса не становятся балконами.
 const h=manual([wing(rectangle(7,8,11,11),[[0,0,4]])],[
  {id:1,wall:3,across:5,floor:2,base:3.2,pts:rectangle(2,2,4,4)},
  {id:2,wall:0,floor:1,base:0,pts:rectangle(0,-2,3,0)},
  {id:3,wall:2,floor:2,base:3.2,pts:rectangle(1,8,3,10),cover:true}
 ]);
 const report=only(h);
 assert.deepEqual(report.balconies.map(b=>b.id),[3]);
 assert.equal(report.pairs.length,1);
 assert.equal(report.summary.nearest.balcony,3);
});
