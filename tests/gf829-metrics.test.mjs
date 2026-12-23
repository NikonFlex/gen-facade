import assert from 'node:assert/strict';
import test from 'node:test';
import {DECOR_REASON, summarize} from '../tools/hybrid/gf829/metrics.mjs';

const EPS = 1e-9;
const close = (a, b, msg) => assert(Math.abs(a - b) <= EPS, `${msg ?? ''}: expected ${b}, got ${a}`);

function makeSynthetic() {
 // Train: 2 houses, 4 rows total
 // ok: 2/4 = 0.5; decor: 1/4 = 0.25
 const train = [
  {
   id: 't1',
   key: 'kt1',
   base: {a: 80, hash: 'ht1', rays: 2},
   rows: [
    {cm: 10, features: {}, repair: null, extra: 0, ok: true, reason: '', hash: 'ht1-0', a: 80},
    {cm: 10, features: {}, repair: null, extra: 0, ok: false, reason: DECOR_REASON},
   ],
  },
  {
   id: 't2',
   key: 'kt2',
   base: {a: 70, hash: 'ht2', rays: 3},
   rows: [
    {cm: 10, features: {}, repair: null, extra: 1, ok: true, reason: '', hash: 'ht2-0', a: 75},
    {cm: 10, features: {}, repair: null, extra: 1, ok: false, reason: 'Потеря света'},
   ],
  },
 ];

 // Test docs: 4 houses
 // h1: row0 fail (DECOR_REASON, no sites), row1 ok (with sites, extra=0, a=90)
 //     rule picks [0, 1] -> fail; net picks [1, 0] -> ok  ==> NET WIN, diffIndex!
 // h2: row0 ok (no sites, extra=1, a=85), row1 fail ('Потеря света', no sites)
 //     rule picks [0, 1] -> ok; net picks [1, 0] -> fail  ==> NET LOSS, diffIndex!
 // h3: row0 ok (no sites, extra=0, a=80), row1 ok (with sites, extra=2, a=95)
 //     rule picks [0, 1] -> ok; net picks [0, 1] -> ok    ==> TIE OK, same top1!
 // h4: empty menu (rows: []), base.a = 60                 ==> TIE FAIL (rollback)!
 const docs = [
  {
   id: 'h1',
   key: 'k1',
   base: {a: 70, hash: 'hb1', rays: 2},
   rows: [
    {cm: 10, features: {}, repair: null, extra: 0, ok: false, reason: DECOR_REASON},
    {cm: 10, features: {}, repair: {walls: [0], sites: [[45, 0, 0]]}, extra: 0, ok: true, reason: '', hash: 'h1-1', a: 90},
   ],
  },
  {
   id: 'h2',
   key: 'k2',
   base: {a: 75, hash: 'hb2', rays: 3},
   rows: [
    {cm: 10, features: {}, repair: null, extra: 1, ok: true, reason: '', hash: 'h2-0', a: 85},
    {cm: 10, features: {}, repair: null, extra: 1, ok: false, reason: 'Потеря света'},
   ],
  },
  {
   id: 'h3',
   key: 'k3',
   base: {a: 80, hash: 'hb3', rays: 1},
   rows: [
    {cm: 10, features: {}, repair: null, extra: 0, ok: true, reason: '', hash: 'h3-0', a: 80},
    {cm: 10, features: {}, repair: {walls: [0], sites: [[17, 0, null]]}, extra: 2, ok: true, reason: '', hash: 'h3-1', a: 95},
   ],
  },
  {
   id: 'h4',
   key: 'k4',
   base: {a: 60, hash: 'hb4', rays: 0},
   rows: [],
  },
 ];

 const orders = {
  h1: {rule: [0, 1], net: [1, 0]},
  h2: {rule: [0, 1], net: [1, 0]},
  h3: {rule: [0, 1], net: [0, 1]},
  h4: {rule: [], net: []},
 };

 // 6 total rows across docs:
 // h1[0]: y_ok=0, y_decor=1 | p_ok=0.2, p_decor=0.8
 // h1[1]: y_ok=1, y_decor=0 | p_ok=0.9, p_decor=0.1
 // h2[0]: y_ok=1, y_decor=0 | p_ok=0.4, p_decor=0.6  (FP for decor, FN for ok)
 // h2[1]: y_ok=0, y_decor=0 | p_ok=0.6, p_decor=0.2  (FP for ok, TN for decor)
 // h3[0]: y_ok=1, y_decor=0 | p_ok=0.6, p_decor=0.2  (tie with h2[1] on ok!)
 // h3[1]: y_ok=1, y_decor=0 | p_ok=0.8, p_decor=0.1
 const scores = {
  h1: [{ok: 0.2, decor: 0.8}, {ok: 0.9, decor: 0.1}],
  h2: [{ok: 0.4, decor: 0.6}, {ok: 0.6, decor: 0.2}],
  h3: [{ok: 0.6, decor: 0.2}, {ok: 0.8, decor: 0.1}],
  h4: [],
 };

 return {docs, orders, scores, train};
}

test('summarize computes top1, oracle with/without sites, paired stats, and failure reasons', () => {
 const {docs, orders, scores, train} = makeSynthetic();
 const res = summarize(docs, orders, scores, train);

 assert.equal(res.houses, 4);
 assert.equal(res.empty, 1);
 assert.equal(res.rows, 6);

 // top1.rule: h1 fail (a=70), h2 ok (a=85, extra=1), h3 ok (a=80, extra=0), h4 empty (a=60)
 assert.equal(res.top1.rule.full, 2);
 assert.equal(res.top1.rule.rollback, 2);
 close(res.top1.rule.meanS, 50);
 close(res.top1.rule.meanA, (70 + 85 + 80 + 60) / 4);
 assert.equal(res.top1.rule.extra, 1);
 assert.equal(res.top1.rule.sites, 0);

 // top1.net: h1 ok (a=90, extra=0, sites=1), h2 fail (a=75), h3 ok (a=80, extra=0), h4 empty (a=60)
 assert.equal(res.top1.net.full, 2);
 assert.equal(res.top1.net.rollback, 2);
 close(res.top1.net.meanS, 50);
 close(res.top1.net.meanA, (90 + 75 + 80 + 60) / 4);
 assert.equal(res.top1.net.extra, 0);
 assert.equal(res.top1.net.sites, 1);

 // oracle: withoutSites solves h2, h3 (2); withSites solves h1, h2, h3 (3); sitesGainIds = ['h1']
 assert.equal(res.oracle.withoutSites.full, 2);
 assert.equal(res.oracle.withSites.full, 3);
 assert.deepEqual(res.oracle.sitesGainIds, ['h1']);
 close(res.oracle.withoutSites.meanA, (70 + 85 + 80 + 60) / 4);
 close(res.oracle.withSites.meanA, (90 + 85 + 95 + 60) / 4);
 assert.equal(res.oracle.withSites.minExtra, 1); // h1:0, h2:1, h3:0

 // paired
 assert.equal(res.paired.wins, 1);
 assert.deepEqual(res.paired.winIds, ['h1']);
 assert.equal(res.paired.losses, 1);
 assert.deepEqual(res.paired.lossIds, ['h2']);
 assert.equal(res.paired.tiesOk, 1);
 assert.equal(res.paired.tiesFail, 1);
 assert.equal(res.paired.ties, 2);
 assert.equal(res.paired.diffIndex, 2);
 assert.deepEqual(res.paired.diffIndexIds, ['h1', 'h2']);

 // reasons
 assert.deepEqual(res.reasons.all, {[DECOR_REASON]: 1, 'Потеря света': 1});
 assert.deepEqual(res.reasons.rule, {[DECOR_REASON]: 1});
 assert.deepEqual(res.reasons.net, {'Потеря света': 1});
});

test('summarize computes exact ROC AUC (with ties), Brier, confusion/precision/recall, and train constant baseline', () => {
 const {docs, orders, scores, train} = makeSynthetic();
 const res = summarize(docs, orders, scores, train);

 // ok: pos=[0.9, 0.4, 0.6, 0.8] (4), neg=[0.2, 0.6] (2) -> 8 pairs:
 // 0.9>0.2, 0.9>0.6 (2); 0.4>0.2, 0.4<0.6 (1); 0.6>0.2, 0.6==0.6 (1.5); 0.8>0.2, 0.8>0.6 (2) => 6.5 / 8 = 0.8125
 const okM = res.predictions.ok;
 assert.equal(okM.n, 6);
 assert.equal(okM.pos, 4);
 assert.equal(okM.neg, 2);
 close(okM.auc, 6.5 / 8, 'ok AUC');
 const expectedOkBrier = (0.2 ** 2 + 0.1 ** 2 + 0.6 ** 2 + 0.6 ** 2 + 0.4 ** 2 + 0.2 ** 2) / 6;
 close(okM.brier, expectedOkBrier, 'ok Brier');
 // ok @0.5: [0.2(0)->0 TN, 0.9(1)->1 TP, 0.4(1)->0 FN, 0.6(0)->1 FP, 0.6(1)->1 TP, 0.8(1)->1 TP]
 assert.deepEqual(okM.confusion, {tp: 3, fp: 1, tn: 1, fn: 1});
 close(okM.precision, 3 / 4);
 close(okM.recall, 3 / 4);
 // ok train constant baseline: pConst = 2/4 = 0.5 -> brier = 0.25, pred>=0.5 always 1 -> tp=4, fp=2, tn=0, fn=0
 close(okM.baseline.rate, 0.5);
 close(okM.baseline.brier, 0.25);
 close(okM.baseline.auc, 0.5);
 assert.deepEqual(okM.baseline.confusion, {tp: 4, fp: 2, tn: 0, fn: 0});
 close(okM.baseline.precision, 4 / 6);
 close(okM.baseline.recall, 1);

 // decor: pos=[0.8] (1), neg=[0.1, 0.6, 0.2, 0.2, 0.1] (5) -> all 5 pairs > => AUC = 1.0
 const decM = res.predictions.decor;
 assert.equal(decM.n, 6);
 assert.equal(decM.pos, 1);
 assert.equal(decM.neg, 5);
 close(decM.auc, 1.0, 'decor AUC');
 const expectedDecorBrier = (0.2 ** 2 + 0.1 ** 2 + 0.6 ** 2 + 0.2 ** 2 + 0.2 ** 2 + 0.1 ** 2) / 6;
 close(decM.brier, expectedDecorBrier, 'decor Brier');
 // decor @0.5: [0.8(1)->1 TP, 0.1(0)->0 TN, 0.6(0)->1 FP, 0.2(0)->0 TN, 0.2(0)->0 TN, 0.1(0)->0 TN]
 assert.deepEqual(decM.confusion, {tp: 1, fp: 1, tn: 4, fn: 0});
 close(decM.precision, 0.5);
 close(decM.recall, 1.0);
 // decor train constant baseline: pConst = 1/4 = 0.25 -> brier = (0.75^2 + 5*0.25^2)/6
 close(decM.baseline.rate, 0.25);
 close(decM.baseline.brier, (0.75 ** 2 + 5 * 0.25 ** 2) / 6);
 assert.deepEqual(decM.baseline.confusion, {tp: 0, fp: 0, tn: 5, fn: 1});
 assert.equal(decM.baseline.precision, null);
 close(decM.baseline.recall, 0);
});

test('decor strictly checks exact DECOR_REASON and rejects invalid inputs', () => {
 const {docs, orders, scores, train} = makeSynthetic();
 // Change h1[0].reason to a substring -> must NOT count as decor!
 docs[0].rows[0].reason = 'Изменился состав прежнего декора (доп)';
 const res = summarize(docs, orders, scores, train);
 assert.equal(res.predictions.decor.pos, 0);
 assert.equal(res.predictions.decor.auc, null);

 // Reject missing order or bad score length
 assert.throws(() => summarize(docs, {...orders, h1: {rule: [0], net: [0, 1]}}, scores, train));
 assert.throws(() => summarize(docs, orders, {...scores, h1: [{ok: 0.5, decor: 0.5}]}, train));
});
