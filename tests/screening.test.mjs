import test from 'node:test';
import assert from 'node:assert/strict';
import {start,submit,validate} from '../tools/hybrid/fresh/panel.mjs';

const deck={version:'trial',cards:{a:{},b:{},c:{}}};
const note='На виде 1 три согласованных оси';
const first={ratings:Array(5).fill('accept'),notes:Array(5).fill(note),confidence:'mid',
  decision:'keep',weak:note,reason:note,known:'no',repair:''};
function vote(state,fields={}){
 return submit(state,{...first,...fields},state.opened+15000);
}
test('first pass contains all projects and one separated repeat',()=>{
 for(let i=0;i<80;i++){
  const state=start(deck,'architect');
  const repeated=state.order.find((k,i)=>state.order.indexOf(k)!==i);
  assert.equal(new Set(state.order).size,3);
  assert.equal(state.order.length,4);
  assert.ok(state.order.lastIndexOf(repeated)-state.order.indexOf(repeated)>1);
  assert.equal(state.stage,'blind');
  assert.equal(validate(state,deck),true);
 }
});
test('neutral snapshots stay unchanged and second pass is once per project',()=>{
 let state=start(deck,'owner');
 const record=structuredClone(first);
 state=submit(state,record,state.opened+7000);
 record.ratings[0]='edit';
 assert.equal(state.answers[0].ratings[0],'accept');
 for(let i=1;i<4;i++)state=vote(state);
 assert.equal(state.stage,'sheets');
 assert.equal(state.answers[0].elapsed,7000);
 const old=JSON.stringify(state.answers);
 assert.throws(()=>vote(state));
 assert.throws(()=>vote(state,{seen:'no',defect:'unknown',document:note}));
 for(let i=0;i<3;i++)state=vote(state,{seen:'yes',defect:'clear',document:note});
 assert.equal(state.stage,'done');
 assert.equal(JSON.stringify(state.answers.slice(0,4)),old);
 assert.equal(new Set(state.answers.slice(4).map(r=>r.key)).size,3);
 assert.throws(()=>vote(state));
 assert.ok(validate(state,deck));
 assert.equal(validate(state,{...deck,version:'other'}),false);
 state.answers[1].key='unrelated';
 assert.equal(validate(state,deck),false);
});
test('insufficient reasons do not pass and inaccessible sources do not force a verdict',()=>{
 let state=start(deck,'other');
 assert.throws(()=>vote(state,{decision:'edit',repair:' '}));
 assert.throws(()=>vote(state,{ratings:['accept']}));
 assert.throws(()=>vote(state,{notes:Array(5).fill(' ')}));
 assert.throws(()=>vote(state,{weak:' '}));
 for(let i=0;i<4;i++)state=vote(state);
 state=vote(state,{seen:'no',decision:'unclear',defect:'unknown',document:note,
                  ratings:Array(5).fill('unknown')});
 assert.equal(state.answers[4].decision,'unclear');
});

function completed(role){
 let state=start(deck,role);
 while(state.stage!=='done'){
  state=vote(state,state.stage==='sheets'?{seen:'yes',defect:'clear',document:note}:{});
 }
 return state;
}
test('aggregation keeps the repeat separate, time, defect and group disagreements',async()=>{
 const {analyze}=await import('../tools/hybrid/fresh/panel_report.mjs');
 const a=completed('architect'),b=completed('owner');
 const repeated=a.order.find((k,i)=>a.order.indexOf(k)!==i);
 const second=a.answers[a.order.lastIndexOf(repeated)];
 second.ratings[0]='unknown';
 const later=b.answers.slice(4).find(x=>x.key===repeated);
 later.ratings[1]='unknown';
 later.defect='conflict';
 later.confidence='high';
 const report=analyze([a,b],deck);
 assert.equal(report.length,3);
 const row=report.find(r=>r.key===repeated);
 assert.equal(row.reviews.length,2);
 assert.deepEqual(row.reviews[0].repeat.groups,[1]);
 assert.equal(row.reviews[0].first.elapsed,15000);
 assert.equal(row.reviews[1].change.confidence,true);
 assert.deepEqual(row.pairs[0].sheets.groups,[2]);
 assert.equal(row.pairs[0].sheets.decision,false);
 assert.equal(row.pairs[0].defect,true);
 assert.equal(row.pairs[0].first.sameRole,false);
 assert.ok(row.flags.includes('document'));
 assert.equal(row.admission,'manual');
 assert.ok(!JSON.stringify(report).includes(note));
});
test('aggregation rejects incomplete, wrong version and repeated exports',async()=>{
 const {analyze}=await import('../tools/hybrid/fresh/panel_report.mjs');
 const a=completed('architect');
 assert.throws(()=>analyze([a,structuredClone(a)],deck));
 assert.throws(()=>analyze([start(deck,'other')],deck));
 assert.throws(()=>analyze([a],{...deck,version:'new'}));
 assert.ok(analyze([a],deck).every(r=>r.flags.includes('single')));
});
test('larger sets preserve all houses and inaccessible originals cannot be approved',()=>{
 const larger={...deck,cards:{...deck.cards,d:{},e:{}}};
 const s=start(larger,'other');
 assert.equal(s.order.length,6);
 assert.ok(validate(s,larger));
 let state=start(deck,'other');
 for(let i=0;i<4;i++)state=vote(state);
 assert.throws(()=>vote(state,{seen:'no',decision:'unclear',defect:'unknown',document:note}));
});
test('common view frame grows with the largest roof and wall',async()=>{
 const {dimensions}=await import('../tools/hybrid/fresh/panel.mjs');
 const frame=dimensions({cards:{a:{views:[{width:24,crown:[[0,10],[24,10]]}]}}});
 assert.ok(frame.width>24&&frame.height>frame.baseline&&frame.baseline>10);
});
test('confidence, time and changes remain flags, never architectural admission',async()=>{
 const {analyze}=await import('../tools/hybrid/fresh/panel_report.mjs');
 const a=completed('architect'),b=completed('owner');
 a.answers[0].confidence='low';
 a.answers[0].elapsed=0;
 a.answers.at(-1).elapsed=1;
 a.answers[0].decision='unclear';
 const report=analyze([a,b],deck);
 const house=report.find(r=>r.key===a.order[0]);
 assert.ok(house.flags.includes('changed'));
 assert.ok(house.flags.includes('low_confidence'));
 assert.ok(house.flags.includes('no_elapsed'));
 assert.ok(report.find(x=>x.key===a.answers.at(-1).key).flags.includes('fast'));
 assert.equal(house.admission,'manual');
});
test('bind only the reviewed edition, same family never counts as two approvals',async()=>{
 const {bound}=await import('../tools/hybrid/fresh/panel_report.mjs');
 const {createHash}=await import('node:crypto');
 const hash=x=>createHash('sha256').update(x).digest('hex');
 const docs=Object.fromEntries(['a','b','c'].map(k=>[k,{family:'f',title:k,hashes:{pdf:k}}]));
 const buffers={deck:JSON.stringify(deck),docs:JSON.stringify(docs)};
 const index=Object.fromEntries(['a','b','c'].map(k=>[k,{family:'f',screen:k,train:false,
  sha256:{pdf:k},version:hash(k),scope:'technical_only'}]));
 const edition='gf783-observation-v1';
 buffers.passports={};
 for(const [project,item] of Object.entries(index)){
  buffers.passports[project]=JSON.stringify({edition,project,...item});
  item.version=hash(buffers.passports[project]);
 }
 const register={edition,projects:index,deck:hash(buffers.deck),docs:hash(buffers.docs)};
 const states=[completed('architect'),completed('owner')];
 const summary=bound(states,buffers,register);
 assert.equal(summary.familiesReviewed,1);
 assert.ok(summary.result.every(r=>r.admission==='manual'&&r.train===false&&r.observation===index[r.key].version));
 assert.throws(()=>bound(states,{...buffers,docs:buffers.docs+' '},register));
 assert.throws(()=>bound(states,{...buffers,deck:buffers.deck+' '},register));
 assert.throws(()=>bound(states,buffers,{...register,edition:'other'}));
 const stale={...buffers.passports,a:buffers.passports.a+' '};
 assert.throws(()=>bound(states,{...buffers,passports:stale},register));
 index.a.sha256.pdf='wrong';
 assert.throws(()=>bound(states,buffers,register));
 index.a.sha256.pdf='a';
 index.a.train=true;
 assert.throws(()=>bound(states,buffers,register));
});
