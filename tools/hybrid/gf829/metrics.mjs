import assert from 'node:assert/strict';

export const DECOR_REASON = 'Изменился состав прежнего декора';

const isProb = v => typeof v === 'number' && Number.isFinite(v) && v >= 0 && v <= 1;
const isDecorFail = row => row.ok === false && row.reason === DECOR_REASON;

function validateOrder(arr, n, label) {
 assert(Array.isArray(arr) && arr.length === n, `${label}: order length mismatch`);
 const seen = new Set(arr);
 assert.equal(seen.size, n, `${label}: duplicate indices in order`);
 for (const idx of arr) {
  assert(Number.isInteger(idx) && idx >= 0 && idx < n, `${label}: invalid index ${idx}`);
 }
}

function rocAuc(labels, probs) {
 const n = labels.length;
 let pos = 0;
 for (const y of labels) if (y) pos += 1;
 const neg = n - pos;
 if (pos === 0 || neg === 0) return null;

 const items = labels.map((y, i) => ({y, p: probs[i]})).sort((a, b) => a.p - b.p);
 let rankSumPos = 0;
 let i = 0;
 while (i < n) {
  let j = i + 1;
  while (j < n && items[j].p === items[i].p) j += 1;
  const avgRank = (i + 1 + j) / 2;
  for (let k = i; k < j; k++) {
   if (items[k].y) rankSumPos += avgRank;
  }
  i = j;
 }
 return (rankSumPos - (pos * (pos + 1)) / 2) / (pos * neg);
}

function binaryStats(labels, probs) {
 const n = labels.length;
 if (n === 0) {
  return {
   n: 0,
   pos: 0,
   neg: 0,
   rate: null,
   auc: null,
   brier: null,
   confusion: {tp: 0, fp: 0, tn: 0, fn: 0},
   precision: null,
   recall: null,
   accuracy: null,
  };
 }
 let pos = 0;
 let brierSum = 0;
 let tp = 0;
 let fp = 0;
 let tn = 0;
 let fn = 0;
 for (let i = 0; i < n; i++) {
  const y = labels[i] ? 1 : 0;
  const p = probs[i];
  pos += y;
  brierSum += (p - y) ** 2;
  const pred = p >= 0.5 ? 1 : 0;
  if (pred === 1 && y === 1) tp += 1;
  else if (pred === 1 && y === 0) fp += 1;
  else if (pred === 0 && y === 0) tn += 1;
  else fn += 1;
 }
 const neg = n - pos;
 return {
  n,
  pos,
  neg,
  rate: pos / n,
  auc: rocAuc(labels, probs),
  brier: brierSum / n,
  confusion: {tp, fp, tn, fn},
  precision: tp + fp > 0 ? tp / (tp + fp) : null,
  recall: tp + fn > 0 ? tp / (tp + fn) : null,
  accuracy: (tp + tn) / n,
 };
}

function constantBaseline(labels, trainRate) {
 assert(isProb(trainRate), `Invalid train constant rate: ${trainRate}`);
 const probs = labels.map(() => trainRate);
 const stats = binaryStats(labels, probs);
 return {
  rate: trainRate,
  auc: stats.auc,
  brier: stats.brier,
  confusion: stats.confusion,
  precision: stats.precision,
  recall: stats.recall,
  accuracy: stats.accuracy,
 };
}

function addReason(map, reason) {
 map[reason] = (map[reason] ?? 0) + 1;
}

function summarizeTop1(docs, orders, key) {
 const n = docs.length;
 let full = 0;
 let rollback = 0;
 let sumA = 0;
 let extra = 0;
 let sites = 0;
 const reasons = {};

 for (const doc of docs) {
  const ord = orders[doc.id][key];
  const row = ord.length > 0 ? doc.rows[ord[0]] : null;
  if (row?.ok === true) {
   full += 1;
   sumA += row.a;
   extra += row.extra;
   if (row.repair?.sites) sites += 1;
  } else {
   rollback += 1;
   sumA += doc.base.a;
   if (row && !row.ok) addReason(reasons, row.reason);
  }
 }

 return {
  stats: {
   full,
   rollback,
   rate: n ? full / n : 0,
   meanS: n ? (100 * full) / n : 0,
   meanA: n ? sumA / n : 0,
   extra,
   sites,
  },
  reasons,
 };
}

function summarizeOracle(docs, includeSites) {
 const n = docs.length;
 let full = 0;
 let sumA = 0;
 let minExtra = 0;
 const ids = [];

 for (const doc of docs) {
  const okRows = doc.rows.filter(r => r.ok === true && (includeSites || !r.repair?.sites));
  if (okRows.length > 0) {
   full += 1;
   ids.push(doc.id);
   sumA += Math.max(...okRows.map(r => r.a));
   minExtra += Math.min(...okRows.map(r => r.extra));
  } else {
   sumA += doc.base.a;
  }
 }

 return {
  full,
  rollback: n - full,
  rate: n ? full / n : 0,
  meanS: n ? (100 * full) / n : 0,
  meanA: n ? sumA / n : 0,
  minExtra,
  ids,
 };
}

export function summarize(docs, orders, scores, train) {
 assert(Array.isArray(docs) && docs.length > 0, 'docs must be non-empty array');
 assert(orders && typeof orders === 'object', 'orders must be object');
 assert(scores && typeof scores === 'object', 'scores must be object');
 assert(Array.isArray(train), 'train must be array');

 let trainRows = 0;
 let trainOk = 0;
 let trainDecor = 0;
 for (const doc of train) {
  assert(Array.isArray(doc?.rows), `Invalid train doc ${doc?.id}`);
  for (const r of doc.rows) {
   assert(typeof r.ok === 'boolean', `Non-boolean ok in train ${doc.id}`);
   trainRows += 1;
   if (r.ok) trainOk += 1;
   if (isDecorFail(r)) trainDecor += 1;
  }
 }
 assert(trainRows > 0, 'train must contain at least one row');

 let empty = 0;
 let totalRows = 0;
 const allReasons = {};
 const okLabels = [];
 const okProbs = [];
 const decorLabels = [];
 const decorProbs = [];

 const winIds = [];
 const lossIds = [];
 const diffIndexIds = [];
 let tiesOk = 0;
 let tiesFail = 0;
 let diffFullOrder = 0;

 for (const doc of docs) {
  const {id, rows, base} = doc;
  assert(typeof id === 'string' && id.length > 0, 'Invalid doc id');
  assert(base && Number.isFinite(base.a), `Invalid base.a for ${id}`);
  assert(Array.isArray(rows), `Invalid rows for ${id}`);
  const ord = orders[id];
  assert(ord && typeof ord === 'object', `Missing orders for ${id}`);
  validateOrder(ord.rule, rows.length, `${id}:rule`);
  validateOrder(ord.net, rows.length, `${id}:net`);
  const sc = scores[id];
  assert(Array.isArray(sc) && sc.length === rows.length, `Invalid scores for ${id}`);

  if (rows.length === 0) empty += 1;
  totalRows += rows.length;

  for (let i = 0; i < rows.length; i++) {
   const r = rows[i];
   const s = sc[i];
   assert(typeof r.ok === 'boolean', `${id}[${i}]: non-boolean ok`);
   assert(s && isProb(s.ok) && isProb(s.decor), `${id}[${i}]: invalid score probabilities`);
   if (!r.ok) addReason(allReasons, r.reason);
   okLabels.push(r.ok ? 1 : 0);
   okProbs.push(s.ok);
   decorLabels.push(isDecorFail(r) ? 1 : 0);
   decorProbs.push(s.decor);
  }

  const ruleRow = ord.rule.length > 0 ? rows[ord.rule[0]] : null;
  const netRow = ord.net.length > 0 ? rows[ord.net[0]] : null;
  const ruleOk = ruleRow?.ok === true;
  const netOk = netRow?.ok === true;
  if (netOk && !ruleOk) winIds.push(id);
  else if (!netOk && ruleOk) lossIds.push(id);
  else if (netOk && ruleOk) tiesOk += 1;
  else tiesFail += 1;

  if (rows.length > 0) {
   if (ord.net[0] !== ord.rule[0]) diffIndexIds.push(id);
   if (ord.net.some((v, idx) => v !== ord.rule[idx])) diffFullOrder += 1;
  }
 }

 const ruleTop1 = summarizeTop1(docs, orders, 'rule');
 const netTop1 = summarizeTop1(docs, orders, 'net');
 const withoutSites = summarizeOracle(docs, false);
 const withSites = summarizeOracle(docs, true);
 const withoutSet = new Set(withoutSites.ids);
 const sitesGainIds = withSites.ids.filter(id => !withoutSet.has(id));

 const okStats = binaryStats(okLabels, okProbs);
 const decorStats = binaryStats(decorLabels, decorProbs);

 return {
  houses: docs.length,
  empty,
  rows: totalRows,
  top1: {
   rule: ruleTop1.stats,
   net: netTop1.stats,
  },
  oracle: {
   withoutSites,
   withSites,
   sitesGainIds,
  },
  paired: {
   wins: winIds.length,
   losses: lossIds.length,
   tiesOk,
   tiesFail,
   ties: tiesOk + tiesFail,
   winIds,
   lossIds,
   diffIndex: diffIndexIds.length,
   diffIndexIds,
   diffFullOrder,
  },
  reasons: {
   all: allReasons,
   rule: ruleTop1.reasons,
   net: netTop1.reasons,
  },
  predictions: {
   ok: {
    ...okStats,
    baseline: constantBaseline(okLabels, trainOk / trainRows),
   },
   decor: {
    ...decorStats,
    baseline: constantBaseline(decorLabels, trainDecor / trainRows),
   },
  },
 };
}
