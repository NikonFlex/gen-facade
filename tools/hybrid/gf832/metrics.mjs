const EPS = 1e-6;
const METHOD_NAMES = ['old', 'rule', 'net', 'control', 'best'];
const PAIRS = {
 netVsControl: ['net', 'control'],
 netVsRule: ['net', 'rule'],
 ruleVsOld: ['rule', 'old'],
 netVsOld: ['net', 'old'],
};

const sumSills = row => (row.sills ?? []).reduce((s, v) => s + Number(v), 0);
const sumAbsShifts = row => (row.shifts ?? []).reduce((s, v) => s + Math.abs(Number(v)), 0);
const rowLoss = row => Math.max(Number(row.loss ?? 0), Number(row.shadow ?? 0), Number(row.third ?? 0));

function costOf(row) {
 return [Number(row.extra ?? 0), sumSills(row), sumAbsShifts(row)];
}

function compareCost(a, b) {
 if (a[0] !== b[0]) return a[0] < b[0] ? -1 : 1;
 if (Math.abs(a[1] - b[1]) > EPS) return a[1] < b[1] ? -1 : 1;
 if (Math.abs(a[2] - b[2]) > EPS) return a[2] < b[2] ? -1 : 1;
 return 0;
}

function summarizeMethod(cases, name) {
 const fullIds = [];
 let sumA = 0;
 let extra = 0;
 let withoutExtra = 0;
 let withoutShift = 0;
 let withoutSill = 0;
 let withoutAllThree = 0;
 let attempts = 0;
 let maxLoss = 0;

 for (const c of cases) {
  const m = c.methods[name];
  attempts += Number(m?.attempts ?? 0);
  const row = m?.row;
  if (!row) {
   sumA += Number(c.baseA);
   continue;
  }
  fullIds.push(c.id);
  sumA += Number(row.a);
  const [ex, sills, shifts] = costOf(row);
  extra += ex;
  const noEx = ex === 0;
  const noSill = sills <= EPS;
  const noShift = shifts <= EPS;
  if (noEx) withoutExtra += 1;
  if (noSill) withoutSill += 1;
  if (noShift) withoutShift += 1;
  if (noEx && noSill && noShift) withoutAllThree += 1;
  const loss = rowLoss(row);
  if (loss > maxLoss) maxLoss = loss;
 }

 return {
  full: fullIds.length,
  fullIds,
  meanA: cases.length ? sumA / cases.length : 0,
  extra,
  withoutExtra,
  withoutShift,
  withoutSill,
  withoutAllThree,
  attempts,
  maxLoss,
 };
}

function summarizePair(cases, nameA, nameB) {
 const wins = [];
 const losses = [];
 let ties = 0;
 let common = 0;
 const sumA = {extra: 0, sills: 0, shifts: 0};
 const sumB = {extra: 0, sills: 0, shifts: 0};
 let costBetter = 0;
 let costEqual = 0;
 let costWorse = 0;

 for (const c of cases) {
  const a = c.methods[nameA]?.row ?? null;
  const b = c.methods[nameB]?.row ?? null;
  if (a && !b) {
   wins.push(c.id);
  } else if (!a && b) {
   losses.push(c.id);
  } else {
   ties += 1;
   if (a && b) {
    common += 1;
    const ca = costOf(a);
    const cb = costOf(b);
    sumA.extra += ca[0];
    sumA.sills += ca[1];
    sumA.shifts += ca[2];
    sumB.extra += cb[0];
    sumB.sills += cb[1];
    sumB.shifts += cb[2];
    const cmp = compareCost(ca, cb);
    if (cmp < 0) costBetter += 1;
    else if (cmp > 0) costWorse += 1;
    else costEqual += 1;
   }
  }
 }

 return {
  wins,
  losses,
  ties,
  common,
  a: sumA,
  b: sumB,
  costBetter,
  costEqual,
  costWorse,
 };
}

export function summarize(cases) {
 const methods = {};
 for (const name of METHOD_NAMES) {
  methods[name] = summarizeMethod(cases, name);
 }
 const paired = {};
 for (const [key, [a, b]] of Object.entries(PAIRS)) {
  paired[key] = summarizePair(cases, a, b);
 }
 return {
  houses: cases.length,
  methods,
  paired,
 };
}
