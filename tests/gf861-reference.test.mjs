import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {referenceData, verifyCodes} from '../tools/hybrid/gf861/gallery/reference.mjs';

test('separate Studio reference retains each original applied code and its exact project', () => {
 const data=referenceData();
 assert.equal(data.houses.length,48);
 assert.equal(data.codes.length,93);
 for(const {id,project,applied} of data.houses){
  const folder='/root/dev/gen-facade-30/tmp/gf37/ready/source/houses/'+id;
  assert.deepEqual(project,JSON.parse(readFileSync(folder+'/project.json')));
  assert.ok(project.input.fixed && project.yard);
  assert.deepEqual(applied,JSON.parse(readFileSync(folder+'/card.json')).applied);
  assert.match(id,/^h\d{2}$/);
 }
 const first=data.codes[0];
 const broken=data.houses.map(h=>({...h,applied:h.applied.filter(code=>code!==first)}));
 assert.throws(()=>verifyCodes(broken,data.codes),/GF37/);
});
