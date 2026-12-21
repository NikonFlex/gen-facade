import test from 'node:test';
import assert from 'node:assert/strict';
import {existsSync} from 'node:fs';
import {load} from '../tools/hybrid/fresh/world33/cases.mjs';
import {extend,checkWing} from '../tools/hybrid/fresh/arch35/annex.mjs';
import {describe} from '../tools/hybrid/fresh/world33/scene.mjs';

const source='tmp/gf31/site',atlas='tmp/gf34/atlas/site';
test('3.5 · крыло с отдельной крышей, проходом из гостиной и садом',
 {skip:!existsSync(source+'/index.html')||!existsSync(atlas+'/houses/h04/project.json')},()=>{
 const {lib}=load(source);
 const project=extend(atlas);
 const study=p=>checkWing(describe(lib,lib.houses,'G1',p));
 const report=study(project);
 assert.equal(report.passages,1);
 assert.equal(report.area,12);
 assert.ok(report.garden);
 const closed=structuredClone(project);
 closed.input.sightlines.joins[0].doors=[];
 assert.throws(()=>study(closed),/проход/);
 const broken=structuredClone(project);
 broken.input.rooms.find(z=>z.wall===3&&z.floor===1&&z.from===0).to=1;
 assert.throws(()=>study(broken),/примыкание/);
});
