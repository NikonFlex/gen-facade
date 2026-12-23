const EPS = 1e-6;

function mean(list, fn) {
 if (!list.length) return 0;
 return list.reduce((sum, x) => sum + fn(x), 0) / list.length;
}

function pickFull(doc) {
 const rows = doc.rows ?? [];
 const rows10 = rows.filter(r => r.cm === 10);
 const rows5 = rows.filter(r => r.cm === 5);
 const ok10 = [];
 const ok5 = [];
 for (let i = 0; i < rows.length; i++) {
  const r = rows[i];
  if (!r || r.ok !== true) continue;
  if (r.cm === 10) ok10.push({idx: i, row: r});
  else if (r.cm === 5) ok5.push({idx: i, row: r});
 }
 const sortBest = list =>
  list.sort((a, b) => {
   if (Math.abs(a.row.a - b.row.a) > EPS) return b.row.a - a.row.a;
   if ((a.row.extra ?? 0) !== (b.row.extra ?? 0)) return (a.row.extra ?? 0) - (b.row.extra ?? 0);
   return a.idx - b.idx;
  });

 if (ok10.length) {
  const best = sortBest(ok10)[0].row;
  return {
   cm: 10,
   s: 100,
   a: best.a,
   extra: best.extra ?? 0,
   probes10: rows10.length,
   probes5: 0,
  };
 }
 if (ok5.length) {
  const best = sortBest(ok5)[0].row;
  return {
   cm: 5,
   s: 50,
   a: best.a,
   extra: best.extra ?? 0,
   probes10: rows10.length,
   probes5: rows5.length,
  };
 }
 return {
  cm: 0,
  s: 0,
  a: doc.base.a,
  extra: 0,
  probes10: rows10.length,
  probes5: rows5.length,
 };
}

function pickBudgeted(doc, order, budget) {
 const rows = doc.rows ?? [];
 const order10 = order.filter(i => rows[i]?.cm === 10);
 const order5 = order.filter(i => rows[i]?.cm === 5);
 let probes10 = 0;
 let probes5 = 0;

 for (const idx of order10.slice(0, budget)) {
  probes10 += 1;
  const r = rows[idx];
  if (r && r.ok === true) {
   return {cm: 10, s: 100, a: r.a, extra: r.extra ?? 0, probes10, probes5};
  }
 }
 for (const idx of order5.slice(0, budget)) {
  probes5 += 1;
  const r = rows[idx];
  if (r && r.ok === true) {
   return {cm: 5, s: 50, a: r.a, extra: r.extra ?? 0, probes10, probes5};
  }
 }
 return {cm: 0, s: 0, a: doc.base.a, extra: 0, probes10, probes5};
}

function aggregate(docs, picks, fullPicks) {
 const full = picks.filter(p => p.cm === 10).length;
 const partial = picks.filter(p => p.cm === 5).length;
 const rollback = picks.filter(p => p.cm === 0).length;
 const probes10 = picks.reduce((s, p) => s + p.probes10, 0);
 const probes5 = picks.reduce((s, p) => s + p.probes5, 0);
 const budgetLosses = [];
 let fallback5When10Existed = 0;

 for (let i = 0; i < docs.length; i++) {
  const got = picks[i];
  const opt = fullPicks[i];
  if (opt.cm === 10 && got.cm === 5) fallback5When10Existed += 1;
  if (got.s < opt.s - EPS) {
   budgetLosses.push({id: docs[i].id, fullCm: opt.cm, gotCm: got.cm, fullS: opt.s, gotS: got.s});
  }
 }

 return {
  houses: docs.length,
  full,
  partial,
  rollback,
  shareAbove0: docs.length ? (full + partial) / docs.length : 0,
  meanS: mean(picks, p => p.s),
  meanA: mean(picks, p => p.a),
  meanExtra: mean(picks, p => p.extra),
  sumExtra: picks.reduce((s, p) => s + p.extra, 0),
  probes10,
  probes5,
  probes: probes10 + probes5,
  fallback5When10Existed,
  budgetLosses,
 };
}

function pairedByS(netPicks, rulePicks) {
 let wins = 0;
 let losses = 0;
 let ties = 0;
 const diffs = [];
 for (let i = 0; i < netPicks.length; i++) {
  const d = netPicks[i].s - rulePicks[i].s;
  diffs.push(d);
  if (d > EPS) wins += 1;
  else if (d < -EPS) losses += 1;
  else ties += 1;
 }
 return {wins, losses, ties, meanDiff: mean(diffs, x => x)};
}

export function summarize(docs, orders) {
 const fullPicks = docs.map(d => pickFull(d));
 const rule1 = docs.map(d => pickBudgeted(d, orders[d.id]?.rule ?? [], 1));
 const rule2 = docs.map(d => pickBudgeted(d, orders[d.id]?.rule ?? [], 2));
 const net1 = docs.map(d => pickBudgeted(d, orders[d.id]?.net ?? [], 1));
 const net2 = docs.map(d => pickBudgeted(d, orders[d.id]?.net ?? [], 2));

 return {
  houses: docs.length,
  full: aggregate(docs, fullPicks, fullPicks),
  rule_1: aggregate(docs, rule1, fullPicks),
  rule_2: aggregate(docs, rule2, fullPicks),
  net_1: aggregate(docs, net1, fullPicks),
  net_2: aggregate(docs, net2, fullPicks),
  paired: {
   b1: pairedByS(net1, rule1),
   b2: pairedByS(net2, rule2),
  },
 };
}

async function runCli() {
 const {root, panel} = await import('./run.mjs');
 const {mkdirSync, readFileSync, renameSync, writeFileSync} = await import('node:fs');
 const {resolve} = await import('node:path');

 const readJson = file => JSON.parse(readFileSync(file, 'utf8'));
 const orders = readJson(resolve(root, 'order.json'));
 const docs621 = [];
 const docs631 = [];

 for (const item of panel()) {
  const doc = readJson(resolve(root, 'test', `${item.id}.json`));
  if (item.id.startsWith('621-')) docs621.push(doc);
  else if (item.id.startsWith('631-')) docs631.push(doc);
 }

 const results = {
  621: summarize(docs621, orders),
  631: summarize(docs631, orders),
 };

 mkdirSync(root, {recursive: true});
 const target = resolve(root, 'results.json');
 const tmp = `${target}.tmp`;
 writeFileSync(tmp, JSON.stringify(results, null, 2));
 renameSync(tmp, target);
}

if (process.argv[1] && process.argv[1].endsWith('/report.mjs')) {
 const {resolve} = await import('node:path');
 const {fileURLToPath} = await import('node:url');
 if (resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  runCli().catch(err => {
   process.stderr.write(`${err?.stack ?? err}\n`);
   process.exit(1);
  });
 }
}
