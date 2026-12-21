import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {Constraint, geometryOnly, roofAt, roofTriangles} from '../../../../tools/hybrid/fresh/synth/core.mjs';

const T = await import(process.env.YARD_THREE);
const read = name => JSON.parse(readFileSync(process.argv[2]+'/'+name+'.json'));
const lib = read('catalog'), {cards} = read('houses');
assert.equal(cards.length,480);
for(const {input:c} of cards){
  assert.deepEqual([c.width,c.depth],[12,9]);
  assert.ok(!c.points && !c.recess && !c.bay && !c.wings);
}
const base = {plan:'bar',width:12,depth:9,grade:0,deck:'none',floors:2,
              roof:'gable',ridgeAt:.5,rise:3};
const build = options => geometryOnly(lib,{...base,...options});
function mesh(h) {
  return roofTriangles(h,T).map(tri => {
    const [x,y,z] = [0,1,2].map(i=>tri.reduce((sum,p)=>sum+p[i]/3,0));
    assert.ok(Math.abs(roofAt(h,x,-z)-y)<1e-7);
    return tri.map(([u,v,w])=>[u,-w,v-h.eaves]);
  });
}
const plans = {};
for(const plan of new Set(cards.map(c=>c.input.plan))){
  const {width,depth} = cards.find(c=>c.input.plan===plan).input;
  const {pts} = build({plan,width,depth,roof:'flat'});
  const count = cards.filter(c=>c.input.plan===plan).length;
  plans[plan] = {pts,count};
  try {
    plans[plan].hip = mesh(build({plan,width,depth,roof:'hip'}));
  } catch(e) {
    if(!(e instanceof Constraint) || !e.message.includes('выпуклого')) throw e;
    plans[plan].hip = null;
  }
}
const profiles = {gable:mesh(build({})),broken:mesh(build({fold:.6,breakRun:.3})),
                  cross:mesh(build({gableForm:'cross'}))};
const decks = [1,2].map(floor=>{
  const h = build({decks:[{wall:2,u:6,span:5,projection:2,floor,cover:true}]});
  return h.platforms.filter(p=>['support','slab','cover'].includes(p.part));
});
const wing = build({wings:[{wall:1,from:1,to:7,depth:3,floors:1,roof:'shed',rise:1}]});
const b = wing.blocks[0];
const seam = wing.walls[1].join.top;
const outer = b.pts.slice(1,3).map(p=>roofAt(b,...p));
console.log(JSON.stringify({three:T.REVISION,plans,profiles,decks,seam,outer}));
