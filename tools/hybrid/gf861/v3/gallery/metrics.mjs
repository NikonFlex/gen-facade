import {
  TASK_STATUS,
  classifyTask,
  compareRecommendations,
  isValidTrial,
  pickRecommended,
  validPortfolioSlots,
} from '../../gallery/labels.mjs';
import {
  computePatchEffect,
  isInvalidJsonTrial,
  summarizeRounds,
} from '../../v2/gallery/postprocess.mjs';

export const V3_METHODS = Object.freeze([
  Object.freeze({ id: 'a', label: 'A · Graph2DSL прямые 9', short: 'A', desc: 'Graph2DSL прямые 9 (общий текстовый IntentEncoder)' }),
  Object.freeze({ id: 'b', label: 'B · Graph2DSL + ранжирование 36→9', short: 'B', desc: 'Graph2DSL + ранжирование 36→9 (общий текстовый IntentEncoder)' }),
  Object.freeze({ id: 'c', label: 'C · Graph2DSL 3+3+3 с ремонтом', short: 'C', desc: 'Graph2DSL 3+3+3 с ремонтом без ранжирования (общий текстовый IntentEncoder)' }),
  Object.freeze({ id: 'full', label: 'Full · 36→3+3+3 (4 модели)', short: 'Full', desc: '36→3+3+3, все четыре модели (общий текстовый IntentEncoder)' }),
  Object.freeze({ id: 'oracle', label: 'Oracle · истинное намерение', short: 'Oracle', desc: 'Как Full с истинным намерением без текстового энкодера (не верхняя граница)' }),
]);

export const NICHES = Object.freeze([0, 1, 2, 3, 4, 5, 6, 7, 8]);

function validNiche(value) {
  return Number.isInteger(value) && value >= 0 && value <= 8 ? value : null;
}

function programSignature(trial) {
  const p = trial?.program ?? {};
  return JSON.stringify([
    p.style?.id ?? null,
    p.style?.variant ?? null,
    p.roof?.type ?? null,
    p.roof?.form ?? null,
    p.finish ?? null,
    p.composition ?? null,
    p.rhythm ?? null,
    trial?.result?.hash ?? null,
  ]);
}

function buildNicheGrid(trials, portfolioSlotSet) {
  return NICHES.map((niche) => {
    const members = (trials ?? []).filter((t) => validNiche(t.niche) === niche);
    const valid = members.filter((t) => t.result?.ok);
    const eligible = valid.filter((t) => t.eligible !== false);
    const inPortfolio = members.filter((t) => portfolioSlotSet.has(t.slot));
    let state = 'empty';
    if (inPortfolio.length) state = 'portfolio';
    else if (eligible.length) state = 'eligible';
    else if (valid.length) state = 'valid';
    else if (members.length) state = 'failed';
    const best = eligible[0] ?? valid[0] ?? members[0] ?? null;
    return {
      niche,
      state,
      slots: members.map((t) => t.slot),
      validCount: valid.length,
      eligibleCount: eligible.length,
      portfolioCount: inPortfolio.length,
      bestSlot: best?.slot ?? null,
      bestScore: best?.result?.ok ? Number(best.score ?? 0) : null,
      bestLight: best?.light ?? null,
      bestPrivacy: best?.privacy ?? null,
    };
  });
}

function firstFullOrEligibleSlot(trials) {
  const sorted = [...(trials ?? [])].sort((a, b) => (a.slot ?? 0) - (b.slot ?? 0));
  const fullHit = sorted.find((t) => t.result?.ok && t.full === true && t.eligible !== false);
  if (fullHit) return fullHit.slot;
  return null;
}

export function computeTaskSummary(task, methodMap, renderedBySlot) {
  const status = classifyTask(task);
  const trials = task?.trials ?? [];
  const valid = trials.filter(isValidTrial);
  const eligible = valid.filter((t) => t.eligible !== false);
  const full = valid.filter((t) => t.full === true);
  const portfolioSlots = validPortfolioSlots(task);
  const validSlotSet = new Set(valid.map((t) => t.slot));
  const front = (task?.front ?? []).filter((slot) => validSlotSet.has(slot));
  const rec = pickRecommended(task);
  const recViews = rec ? renderedBySlot.get(rec.slot) : null;
  const portfolioTrials = portfolioSlots.map((slot) => trials.find((t) => t.slot === slot)).filter(Boolean);
  const uniqueValidNiches = [...new Set(valid.map((t) => validNiche(t.niche)).filter((n) => n !== null))].sort((x, y) => x - y);
  const uniquePortfolioNiches = [...new Set(portfolioTrials.map((t) => validNiche(t.niche)).filter((n) => n !== null))].sort((x, y) => x - y);
  const idx = V3_METHODS.findIndex((m) => m.id === task?.method);
  const prevMethod = idx > 0 ? methodMap?.[V3_METHODS[idx - 1].id] : null;
  const vsA = task?.method !== 'a' ? (compareRecommendations(task, methodMap?.a) ? 'win' : compareRecommendations(methodMap?.a, task) ? 'loss' : 'tie') : null;
  const vsPrev = prevMethod ? (compareRecommendations(task, prevMethod) ? 'win' : compareRecommendations(prevMethod, task) ? 'loss' : 'tie') : null;
  const refusalCodes = [...new Set(
    trials.filter((t) => !t?.result?.ok).flatMap((t) => (t?.result?.diagnostics ?? []).map((d) => d.code).filter(Boolean)),
  )];

  return {
    status,
    totalTrials: trials.length,
    validCount: valid.length,
    eligibleCount: eligible.length,
    fullCount: full.length,
    portfolioCount: portfolioSlots.length,
    frontCount: front.length,
    distinctValidCount: new Set(valid.map(programSignature)).size,
    distinctPortfolioCount: new Set(portfolioTrials.map(programSignature)).size,
    uniqueValidNiches,
    uniquePortfolioNiches,
    intentCount: Array.isArray(task?.intent) ? task.intent.length : 0,
    invalidJsonCount: trials.filter(isInvalidJsonTrial).length,
    patchCount: trials.filter((t) => Boolean(t?.patch && typeof t.patch === 'object')).length,
    roundsCount: summarizeRounds(trials).length,
    recommendedSlot: rec?.slot ?? null,
    bestScore: rec ? Number(rec.score ?? 0) : 0,
    bestLight: rec?.light ?? null,
    bestPrivacy: rec?.privacy ?? null,
    firstFullSlot: firstFullOrEligibleSlot(trials),
    previewSheetSvg: recViews?.sheet ?? null,
    previewPlanSvg: recViews?.plan ?? null,
    refusalCodes,
    vsA,
    vsPrev,
    beatsA: vsA === 'win',
    beatsPrev: vsPrev === 'win',
  };
}

function mean(values) {
  if (!values.length) return 0;
  return Number((values.reduce((sum, x) => sum + x, 0) / values.length).toFixed(4));
}

function deltaObj(after, before) {
  return {
    deltaValidRate: Number((after.validRate - before.validRate).toFixed(4)),
    deltaEligibleRate: Number((after.eligibleRate - before.eligibleRate).toFixed(4)),
    deltaBriefScore: Number((after.avgBriefScore - before.avgBriefScore).toFixed(4)),
    deltaFullRate: Number((after.fullTaskRate - before.fullTaskRate).toFixed(4)),
    deltaPortfolioGe2Rate: Number((after.portfolioGe2Rate - before.portfolioGe2Rate).toFixed(4)),
    deltaPortfolioNiches: Number((after.avgPortfolioNiches - before.avgPortfolioNiches).toFixed(4)),
    deltaCostToFull: Number((after.avgCostToFull - before.avgCostToFull).toFixed(4)),
  };
}

export function computeDatasetSummary(housesIndex, briefIds) {
  const methods = {};
  for (const m of V3_METHODS) {
    let tasks = 0;
    let totalTrials = 0;
    let validTrials = 0;
    let eligibleTrials = 0;
    let fullTasks = 0;
    let portfolioGe2Count = 0;
    let singleCount = 0;
    let validOnlyCount = 0;
    let allFailedCount = 0;
    let invalidJsonTrials = 0;
    let patchTrials = 0;
    let beatsACount = 0;
    const scores = [];
    const validNiches = [];
    const portNiches = [];
    const costs = [];

    for (const h of housesIndex ?? []) {
      for (const bId of briefIds ?? []) {
        const t = h.tasks?.[bId]?.[m.id];
        if (!t || t.status === TASK_STATUS.MISSING) continue;
        tasks += 1;
        totalTrials += t.totalTrials ?? 0;
        validTrials += t.validCount ?? 0;
        eligibleTrials += t.eligibleCount ?? 0;
        invalidJsonTrials += t.invalidJsonCount ?? 0;
        patchTrials += t.patchCount ?? 0;
        if ((t.fullCount ?? 0) > 0 && (t.portfolioCount ?? 0) > 0) fullTasks += 1;
        if (t.status === TASK_STATUS.PORTFOLIO) portfolioGe2Count += 1;
        else if (t.status === TASK_STATUS.SINGLE) singleCount += 1;
        else if (t.status === TASK_STATUS.VALID_ONLY) validOnlyCount += 1;
        else if (t.status === TASK_STATUS.ALL_FAILED) allFailedCount += 1;
        if (t.beatsA) beatsACount += 1;
        scores.push((t.portfolioCount ?? 0) > 0 ? Number(t.bestScore ?? 0) : 0);
        validNiches.push((t.uniqueValidNiches ?? []).length);
        portNiches.push((t.uniquePortfolioNiches ?? []).length);
        costs.push(t.firstFullSlot ?? ((t.totalTrials || 9) + 1));
      }
    }

    methods[m.id] = {
      id: m.id,
      tasks,
      totalTrials,
      validTrials,
      eligibleTrials,
      validRate: totalTrials ? Number((validTrials / totalTrials).toFixed(4)) : 0,
      eligibleRate: totalTrials ? Number((eligibleTrials / totalTrials).toFixed(4)) : 0,
      avgBriefScore: mean(scores),
      fullTasks,
      fullTaskRate: tasks ? Number((fullTasks / tasks).toFixed(4)) : 0,
      portfolioGe2Count,
      portfolioGe2Rate: tasks ? Number((portfolioGe2Count / tasks).toFixed(4)) : 0,
      singleCount,
      validOnlyCount,
      allFailedCount,
      invalidJsonTrials,
      patchTrials,
      beatsACount,
      avgValidNiches: mean(validNiches),
      avgPortfolioNiches: mean(portNiches),
      avgCostToFull: mean(costs),
    };
  }

  return {
    methods,
    ablationDeltas: {
      bVsA: deltaObj(methods.b, methods.a),
      cVsA: deltaObj(methods.c, methods.a),
      fullVsC: deltaObj(methods.full, methods.c),
      fullVsA: deltaObj(methods.full, methods.a),
      oracleVsFull: deltaObj(methods.oracle, methods.full),
    },
  };
}

export function chooseInterestingHouseId(housesIndex, briefIds) {
  const firstBrief = briefIds?.[0] ?? 'light';
  const scored = (housesIndex ?? []).map((h, order) => {
    const full = h.tasks?.[firstBrief]?.full;
    const multi = (full?.portfolioCount ?? 0) >= 2 ? 1 : 0;
    const beats = full?.vsA === 'win' ? 1 : 0;
    const niches = (full?.uniquePortfolioNiches ?? []).length;
    const distinct = full?.distinctPortfolioCount ?? 0;
    const valid = full?.validCount ?? 0;
    return { id: h.id, order, multi, beats, niches, distinct, valid };
  });
  scored.sort(
    (x, y) =>
      y.multi - x.multi ||
      y.beats - x.beats ||
      y.niches - x.niches ||
      y.distinct - x.distinct ||
      y.valid - x.valid ||
      x.order - y.order,
  );
  return scored[0]?.id ?? null;
}

export function enrichV3HouseDetail(detail, raw, summaryTasksByBrief) {
  const rawTaskMap = new Map();
  for (const task of raw.tasks ?? []) {
    rawTaskMap.set(`${task.brief}:${task.method}`, task);
  }
  detail.graph = raw.graph ?? null;
  detail.version = 'v0.3';

  for (const [briefId, methodMap] of Object.entries(detail.tasks ?? {})) {
    const summaryMap = summaryTasksByBrief?.[briefId] ?? {};
    for (const [methodId, taskDetail] of Object.entries(methodMap)) {
      const rawTask = rawTaskMap.get(`${briefId}:${methodId}`);
      const rawBySlot = new Map((rawTask?.trials ?? []).map((t) => [t.slot, t]));

      for (const trial of taskDetail.trials ?? []) {
        const rt = rawBySlot.get(trial.slot) ?? {};
        trial.round = Number.isInteger(rt.round) ? rt.round : null;
        trial.niche = validNiche(rt.niche);
        trial.dsl = Object.hasOwn(rt, 'dsl') ? rt.dsl : null;
        trial.patch = rt.patch && typeof rt.patch === 'object' ? rt.patch : null;
        trial.passport = rt.passport && typeof rt.passport === 'object' ? rt.passport : null;
        trial.invalidJson = isInvalidJsonTrial(rt);
      }

      const bySlot = new Map((taskDetail.trials ?? []).map((t) => [t.slot, t]));
      for (const trial of taskDetail.trials ?? []) {
        trial.patchEffect = computePatchEffect(trial, bySlot);
      }

      const portSet = new Set(taskDetail.portfolio ?? []);
      taskDetail.intent = Array.isArray(rawTask?.intent) ? rawTask.intent : [];
      taskDetail.nicheGrid = buildNicheGrid(taskDetail.trials, portSet);
      taskDetail.roundSummary = summarizeRounds(taskDetail.trials);
      taskDetail.summary = summaryMap[methodId] ?? null;
    }
  }
  return detail;
}
