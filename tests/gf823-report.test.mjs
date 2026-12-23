import assert from 'node:assert/strict';
import test from 'node:test';
import {buildReport} from '../tools/hybrid/gf823/report.mjs';

function makeMetric(s, a, loss, width, hash, extra = 0) {
 return {s, a, loss, width, finish: 100, shutters: 100, hash, extra};
}

function makeFixture() {
 const h1OldProj = {id: 'p1-old'};
 const h1BestProj = {id: 'p1-best'};
 const h2OldProj = {id: 'p2-old'};
 const h2BestProj = {id: 'p2-best'};
 const h3OldProj = {id: 'p3-old'};
 const h3BestProj = {id: 'p3-best'};

 const gf822 = new Map([
  ['601-h01', {project: h1OldProj, picks: {best: 0}, rows: [{hash: 'h1-old'}]}],
  ['601-h02', {project: h2OldProj, picks: {best: 0}, rows: [{hash: 'h2-old'}]}],
  ['601-h03', {project: h3OldProj, picks: {best: 0}, rows: [{hash: 'h3-old'}]}],
 ]);

 const docs = [
  {
   id: '601-h01',
   key: 'k1',
   status: 'prior',
   old: makeMetric(100, 100, 0, 100, 'h1-old', 0),
   local: makeMetric(100, 100, 0, 100, 'h1-old', 0),
   best: makeMetric(100, 100, 0, 100, 'h1-old', 0),
   total: 0,
   blocked: {},
   rows: [],
   project: h1BestProj,
  },
  {
   id: '601-h02',
   key: 'k2',
   status: 'gain',
   old: makeMetric(66.6667, 85, 1, 0, 'h2-old', 0),
   local: makeMetric(66.6667, 85, 1, 0, 'h2-old', 0),
   best: makeMetric(100, 80, 2, 100, 'h2-best', 1),
   total: 4,
   blocked: {'симметрия; Неверное число типоразмеров': 2},
   rows: [
    {ok: false, reason: 'Потеря света: 6%', extra: 0, changes: [[0, 0]], remote: false},
    {ok: true, reason: '', extra: 1, changes: [[0, 0], [1, 0]], remote: true},
   ],
   project: h2BestProj,
  },
  {
   id: '601-h03',
   key: 'k3',
   status: 'blocked',
   old: makeMetric(66.6667, 80, 0.5, 0, 'h3-old', 0),
   local: makeMetric(66.6667, 80, 0.5, 0, 'h3-old', 0),
   best: makeMetric(66.6667, 80, 0.5, 0, 'h3-old', 0),
   total: 5,
   blocked: {'симметрия': 3, 'Неверное число типоразмеров': 1},
   rows: [{ok: false, reason: 'Нарушены applied, outlets, геометрия и обзор', extra: 1, changes: [[0, 0]], remote: false}],
   project: h3BestProj,
  },
 ];

 const calls = [];
 const render = (id, oldP, bestP) => {
  calls.push({id, oldP, bestP});
  return [{wall: 0, id}];
 };

 return {docs, gf822, render, calls};
}

test('buildReport computes results and gallery with fake render and clean Russian issues', () => {
 const {docs, gf822, render, calls} = makeFixture();
 const {results, gallery} = buildReport(docs, gf822, render);

 assert.equal(results.houses, 3);
 assert.deepEqual(results.status, {prior: 1, gain: 1, blocked: 1});
 assert.equal(results.methods.old.width100, 1);
 assert.equal(results.methods.best.width100, 2);
 // S=100 counts as full even when A=80
 assert.equal(results.methods.best.full, 2);
 assert.equal(results.methods.best.maxLoss, 2);
 assert.equal(results.totals.combinations, 9);
 assert.equal(results.totals.screenBlocked, 6);
 assert.equal(results.totals.attempts, 3);
 assert.equal(results.totals.rejectedAttempts, 2);
 assert.equal(results.totals.winnerExtra, 1);

 assert.equal(gallery.cases.length, 3);
 assert.equal(calls.length, 3);
 assert.deepEqual(calls[1], {id: '601-h02', oldP: {id: 'p2-old'}, bestP: {id: 'p2-best'}});

 const blockedCase = gallery.cases.find(c => c.id === '601-h03');
 assert.ok(blockedCase.issues.length >= 1 && blockedCase.issues.length <= 3);
 // Replay refusal reason comes first and jargon terms are translated
 assert.match(blockedCase.issues[0], /состав деталей/);
 assert.match(blockedCase.issues[0], /выпуски водоотвода/);
 assert.doesNotMatch(blockedCase.issues[0], /\bapplied\b|\boutlets\b|геометрия|обзор/i);
 for (const line of blockedCase.issues) {
  assert.equal(line.includes(':'), false);
  assert.equal(line.includes(';'), false);
 }
});

test('buildReport rejects old.hash mismatch, bad total, and non-zero prior total', () => {
 // old.hash mismatch
 {
  const {docs, gf822, render} = makeFixture();
  docs[0].old.hash = 'wrong';
  assert.throws(() => buildReport(docs, gf822, render), /hash/i);
 }
 // bad total
 {
  const {docs, gf822, render} = makeFixture();
  docs[1].total = 99;
  assert.throws(() => buildReport(docs, gf822, render), /total|счётчик/i);
 }
 // non-zero prior total
 {
  const {docs, gf822, render} = makeFixture();
  docs[0].total = 1;
  docs[0].blocked = {'симметрия': 1};
  assert.throws(() => buildReport(docs, gf822, render), /prior/i);
 }
});

test('the gallery identifies affected elements and the direction of privacy loss',()=>{
 const {docs,gf822,render}=makeFixture();
 const blocked=docs[2];
 blocked.rows[0].reason='Изменился состав прежнего декора';
 blocked.rows.push({ok:false,reason:'обзор; геометрия; лучи комнаты 1-4'});
 blocked.total++;
 const evidence=new Map([
  [blocked.id+'/0','Изменился состав деталей на стене 6 — Вентиляционные выходы'],
  [blocked.id+'/1','Новые нарушения пропорций окна']
 ]);
 const issues=buildReport(docs,gf822,render,evidence).gallery.cases[2].issues.join(' ');
 assert.match(issues,/Вентиляционные выходы/);
 assert.match(issues,/пропорций окна/);
 assert.match(issues,/с улицы/);
});
