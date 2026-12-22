import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import {RULES, issuesFor} from '../tools/hybrid/gf82/limits.mjs';

const REQUIRED_IDS = [
 'windows-not-materialized',
 'drain-uncovered',
 'low-rise',
 'forbidden-field',
 'unchanged',
 'budget',
 'no-effect',
 'unavailable',
];

test('RULES has unique Russian entries with required ids and fields', () => {
 assert.ok(Array.isArray(RULES) && RULES.length >= 25);
 const ids = new Set();
 for (const rule of RULES) {
  assert.ok(!ids.has(rule.id), `duplicate rule id: ${rule.id}`);
  ids.add(rule.id);
  for (const field of ['id', 'label', 'why', 'next', 'type']) {
   assert.equal(typeof rule[field], 'string', `${rule.id}.${field} must be string`);
   assert.ok(rule[field].trim().length > 0, `${rule.id}.${field} must be non-empty`);
  }
 }
 for (const id of REQUIRED_IDS) {
  assert.ok(ids.has(id), `missing required rule id: ${id}`);
 }
});

test('issuesFor splits on semicolon, handles empty, and never hides unknown', () => {
 assert.deepEqual(issuesFor(''), []);
 assert.deepEqual(issuesFor('   ;  '), []);

 const multi = issuesFor('outlets; свет комнаты 1-4; Вальмовая крыша требует выпуклого плана');
 assert.equal(multi.length, 3);
 assert.deepEqual(
  multi.map(r => r.id),
  ['outlets', 'light-room', 'roof-convex'],
 );

 const unk = issuesFor('совершенно новая причина 123');
 assert.equal(unk.length, 1);
 assert.equal(unk[0].id, 'unknown');
 assert.ok(unk[0].why.includes('совершенно новая причина 123'));
});

test('issuesFor covers 100% of real refusal reasons in gf8 and gf8-linked rows', () => {
 const unknown = new Set();
 for (const dir of ['outputs/gf8/rows', 'outputs/gf8-linked/rows']) {
  if (!fs.existsSync(dir)) continue;
  for (const file of fs.readdirSync(dir).filter(f => f.endsWith('.json'))) {
   const doc = JSON.parse(fs.readFileSync(path.join(dir, file), 'utf8'));
   const items = [];
   if (doc.rows) {
    for (const r of doc.rows) {
     if (!r.ok) items.push(r.reason === 'inapplicable' ? r.detail || r.reason : r.reason);
    }
   }
   if (doc.jobs) {
    for (const j of doc.jobs) {
     for (const t of j.trials || []) if (!t.ok) items.push(t.reason);
    }
   }
   for (const raw of items) {
    for (const issue of issuesFor(raw)) {
     if (issue.id === 'unknown') unknown.add(issue.why);
    }
   }
  }
 }
 assert.equal(unknown.size, 0, `Unmapped reasons: ${[...unknown].join(' | ')}`);
});
