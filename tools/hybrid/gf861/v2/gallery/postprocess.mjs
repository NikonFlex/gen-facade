const INVALID_JSON_CODES = new Set(['JSON_INVALID', 'INVALID_JSON', 'PARSE_ERROR', 'BAD_JSON']);

export function isInvalidJsonTrial(trial) {
  if (!trial || typeof trial !== 'object') return false;
  if (trial.parseError) return true;
  const diags = trial.result?.diagnostics;
  if (Array.isArray(diags) && diags.some((d) => INVALID_JSON_CODES.has(String(d?.code ?? '')))) {
    return true;
  }
  return typeof trial.dsl === 'string' && !trial.result?.ok;
}

function numOrNull(value) {
  return value === null || value === undefined || Number.isNaN(Number(value)) ? null : Number(value);
}

function diffValue(after, before) {
  const a = numOrNull(after);
  const b = numOrNull(before);
  if (a === null || b === null) return null;
  return Number((a - b).toFixed(3));
}

function diffChecks(afterChecks, baseChecks) {
  const keys = [...new Set([...Object.keys(afterChecks ?? {}), ...Object.keys(baseChecks ?? {})])];
  const gained = [];
  const lost = [];
  for (const key of keys) {
    const a = Boolean(afterChecks?.[key]);
    const b = Boolean(baseChecks?.[key]);
    if (a && !b) gained.push(key);
    if (!a && b) lost.push(key);
  }
  return { gained, lost };
}

export function computePatchEffect(trial, trialsBySlot) {
  const patch = trial?.patch;
  if (!patch || typeof patch !== 'object') return null;
  const baseSlot = patch.base ?? null;
  const base = baseSlot !== null ? trialsBySlot.get(baseSlot) ?? null : null;
  const baseOk = Boolean(base?.result?.ok);
  const afterOk = Boolean(trial?.result?.ok);
  const deltaLight = baseOk && afterOk ? diffValue(trial.light, base.light) : null;
  const deltaPrivacy = baseOk && afterOk ? diffValue(trial.privacy, base.privacy) : null;
  const deltaScore = baseOk && afterOk ? diffValue(trial.score ?? 0, base.score ?? 0) : null;
  const { gained, lost } = baseOk && afterOk ? diffChecks(trial.checks, base.checks) : { gained: [], lost: [] };
  const eligibleGain = afterOk && trial.eligible === true && (!baseOk || base.eligible !== true);
  const improved = afterOk && (
    !baseOk ||
    eligibleGain ||
    (deltaScore !== null && deltaScore > 0) ||
    (deltaScore === 0 && (
      (deltaLight !== null && deltaLight > 0) ||
      (deltaPrivacy !== null && deltaPrivacy < 0)
    ))
  );
  return {
    baseSlot,
    baseOk,
    afterOk,
    baseScore: baseOk ? Number(base.score ?? 0) : 0,
    afterScore: afterOk ? Number(trial.score ?? 0) : 0,
    baseLight: baseOk ? numOrNull(base.light) : null,
    afterLight: afterOk ? numOrNull(trial.light) : null,
    basePrivacy: baseOk ? numOrNull(base.privacy) : null,
    afterPrivacy: afterOk ? numOrNull(trial.privacy) : null,
    baseEligible: baseOk && base.eligible !== false,
    afterEligible: afterOk && trial.eligible !== false,
    deltaScore,
    deltaLight,
    deltaPrivacy,
    gainedChecks: gained,
    lostChecks: lost,
    eligibleGain,
    improved,
  };
}

export function summarizeRounds(trials) {
  const buckets = new Map();
  for (const trial of trials ?? []) {
    const round = Number.isInteger(trial.round) ? trial.round : 0;
    if (!buckets.has(round)) buckets.set(round, []);
    buckets.get(round).push(trial);
  }
  return [...buckets.entries()]
    .sort((a, b) => a[0] - b[0])
    .map(([round, list]) => {
      const valid = list.filter((t) => t.result?.ok);
      const eligible = valid.filter((t) => t.eligible !== false);
      const full = valid.filter((t) => t.full === true);
      const lights = valid.map((t) => numOrNull(t.light)).filter((v) => v !== null);
      const privs = valid.map((t) => numOrNull(t.privacy)).filter((v) => v !== null);
      return {
        round,
        total: list.length,
        validCount: valid.length,
        eligibleCount: eligible.length,
        fullCount: full.length,
        patchedCount: list.filter((t) => Boolean(t.patch && typeof t.patch === 'object')).length,
        invalidJsonCount: list.filter(isInvalidJsonTrial).length,
        failedCount: list.length - valid.length,
        bestScore: eligible.length ? Math.max(...eligible.map((t) => Number(t.score ?? 0))) : 0,
        bestLight: lights.length ? Math.max(...lights) : null,
        bestPrivacy: privs.length ? Math.min(...privs) : null,
      };
    });
}

function comparePair(agentSummary, otherSummary) {
  if (!agentSummary || !otherSummary) return null;
  const aHas = (agentSummary.portfolioCount ?? 0) > 0;
  const bHas = (otherSummary.portfolioCount ?? 0) > 0;
  const aScore = aHas ? Number(agentSummary.bestScore ?? 0) : 0;
  const bScore = bHas ? Number(otherSummary.bestScore ?? 0) : 0;
  let verdict = 'tie';
  if (aHas && !bHas) verdict = 'win';
  else if (!aHas && bHas) verdict = 'loss';
  else if (aHas && bHas) {
    if (Math.abs(aScore - bScore) > 1e-9) verdict = aScore > bScore ? 'win' : 'loss';
    else if (agentSummary.portfolioCount !== otherSummary.portfolioCount) {
      verdict = agentSummary.portfolioCount > otherSummary.portfolioCount ? 'win' : 'loss';
    }
  }
  return {
    verdict,
    agentScore: aScore,
    otherScore: bScore,
    deltaScore: Number((aScore - bScore).toFixed(3)),
    deltaLight: diffValue(agentSummary.bestLight, otherSummary.bestLight),
    deltaPrivacy: diffValue(agentSummary.bestPrivacy, otherSummary.bestPrivacy),
    deltaPortfolio: (agentSummary.portfolioCount ?? 0) - (otherSummary.portfolioCount ?? 0),
    deltaValid: (agentSummary.validCount ?? 0) - (otherSummary.validCount ?? 0),
  };
}

export function compareAgainstBaselines(summaryByMethod) {
  const agent = summaryByMethod?.agent;
  if (!agent) return {};
  return {
    random: comparePair(agent, summaryByMethod.random),
    once: comparePair(agent, summaryByMethod.once),
    b0: comparePair(agent, summaryByMethod.b0),
  };
}

export function enrichHouseDetail(detail, raw, summaryTasksByBrief) {
  const rawTaskMap = new Map();
  for (const task of raw.tasks ?? []) {
    rawTaskMap.set(`${task.brief}:${task.method}`, task);
  }

  detail.graph = raw.graph ?? null;
  detail.version = 'v0.2';

  for (const [briefId, methodMap] of Object.entries(detail.tasks ?? {})) {
    const summaryMap = summaryTasksByBrief?.[briefId] ?? {};
    for (const [methodId, taskDetail] of Object.entries(methodMap)) {
      // Remove legacy v0.1 choices/menu fields cleanly.
      delete taskDetail.rounds;
      delete taskDetail.feedback;
      delete taskDetail.directions;

      const rawTask = rawTaskMap.get(`${briefId}:${methodId}`);
      const rawBySlot = new Map((rawTask?.trials ?? []).map((t) => [t.slot, t]));

      for (const trial of taskDetail.trials ?? []) {
        const rawTrial = rawBySlot.get(trial.slot) ?? {};
        trial.round = Number.isInteger(rawTrial.round) ? rawTrial.round : null;
        trial.dsl = Object.hasOwn(rawTrial, 'dsl') ? rawTrial.dsl : null;
        trial.patch = rawTrial.patch && typeof rawTrial.patch === 'object' ? rawTrial.patch : null;
        trial.passport = rawTrial.passport && typeof rawTrial.passport === 'object' ? rawTrial.passport : null;
        trial.invalidJson = isInvalidJsonTrial(rawTrial);
      }

      const bySlot = new Map((taskDetail.trials ?? []).map((t) => [t.slot, t]));
      for (const trial of taskDetail.trials ?? []) {
        trial.patchEffect = computePatchEffect(trial, bySlot);
      }

      taskDetail.roundSummary = summarizeRounds(taskDetail.trials);
      taskDetail.vsBaselines = methodId === 'agent' ? compareAgainstBaselines(summaryMap) : null;
    }
  }
  return detail;
}
