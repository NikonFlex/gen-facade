import {summarize as baseSummarize} from '../gf832/metrics.mjs';

const PAIRS = {
 netVsOld: ['net', 'old'],
 netVsControl: ['net', 'control'],
 netVsRule: ['net', 'rule'],
 controlVsOld: ['control', 'old'],
};

function controlVsOldPair(cases) {
 // Reuse gf832's exact paired calculation by swapping control into the net slot.
 const mapped = cases.map(c => ({
  ...c,
  methods: {
   ...c.methods,
   net: c.methods.control,
   control: c.methods.old,
  },
 }));
 return baseSummarize(mapped).paired.netVsControl;
}

function secondStageForPair(cases, nameA, nameB) {
 const affectedIds = [];
 const affWins = [];
 const affLosses = [];
 let affTies = 0;

 const firstWins = [];
 const firstLosses = [];
 let firstTies = 0;
 let bothOk = 0;
 let neitherOk = 0;
 let firstHouses = 0;

 for (const c of cases) {
  const ma = c.methods[nameA];
  const mb = c.methods[nameB];
  const sa = ma?.second ?? [];
  const sb = mb?.second ?? [];
  if (!sa.length && !sb.length) continue;

  affectedIds.push(c.id);
  const okA = Boolean(ma?.row);
  const okB = Boolean(mb?.row);
  if (okA && !okB) affWins.push(c.id);
  else if (!okA && okB) affLosses.push(c.id);
  else affTies += 1;

  firstHouses += 1;
  const hitA = sa[0]?.ok === true;
  const hitB = sb[0]?.ok === true;
  if (hitA && !hitB) {
   firstWins.push(c.id);
  } else if (!hitA && hitB) {
   firstLosses.push(c.id);
  } else {
   firstTies += 1;
   if (hitA && hitB) bothOk += 1;
   else neitherOk += 1;
  }
 }

 return {
  affectedIds,
  affected: {
   houses: affectedIds.length,
   wins: affWins,
   losses: affLosses,
   ties: affTies,
  },
  firstExtra: {
   houses: firstHouses,
   wins: firstWins,
   losses: firstLosses,
   ties: firstTies,
   bothOk,
   neitherOk,
  },
 };
}

export function summarize(cases) {
 const base = baseSummarize(cases);
 const paired = {
  ...base.paired,
  controlVsOld: controlVsOldPair(cases),
 };
 const secondStage = {};
 for (const [key, [nameA, nameB]] of Object.entries(PAIRS)) {
  secondStage[key] = secondStageForPair(cases, nameA, nameB);
 }
 return {
  ...base,
  paired,
  secondStage,
 };
}

export function reliability(docs, scores) {
 let totalRows = 0;
 let totalSq = 0;
 let nonEmptyHouses = 0;
 let sumHouseBrier = 0;

 for (const doc of docs) {
  const list = scores?.[doc.id];
  if (!Array.isArray(list) || list.length !== doc.rows.length) {
   throw new Error(`${doc.id}: несовпадение длины scores и rows`);
  }
  if (!doc.rows.length) continue;
  let houseSq = 0;
  for (let i = 0; i < doc.rows.length; i++) {
   const ok = doc.rows[i]?.ok;
   const p = list[i]?.ok;
   if (typeof ok !== 'boolean') throw new Error(`${doc.id}[${i}]: ok должен быть boolean`);
   if (typeof p !== 'number' || !Number.isFinite(p) || p < 0 || p > 1) {
    throw new Error(`${doc.id}[${i}]: вероятность ok вне [0, 1]`);
   }
   const err = p - (ok ? 1 : 0);
   houseSq += err * err;
  }
  totalRows += doc.rows.length;
  totalSq += houseSq;
  nonEmptyHouses += 1;
  sumHouseBrier += houseSq / doc.rows.length;
 }

 return {
  rows: totalRows,
  houses: nonEmptyHouses,
  rowBrier: totalRows ? totalSq / totalRows : 0,
  houseBrier: nonEmptyHouses ? sumHouseBrier / nonEmptyHouses : 0,
 };
}
