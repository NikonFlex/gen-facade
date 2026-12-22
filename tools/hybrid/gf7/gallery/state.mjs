import { FRAMING_MODES, GOAL_IDS, STEP_OUTCOMES, classifyStepOutcome } from './schema.mjs';

export const LOAD_STATES = Object.freeze({
  IDLE: 'idle',
  LOADING: 'loading',
  READY: 'ready',
  FAILED: 'failed',
});

const ALLOWED_TRANSITIONS = Object.freeze({
  [LOAD_STATES.IDLE]: new Set([LOAD_STATES.LOADING]),
  [LOAD_STATES.LOADING]: new Set([LOAD_STATES.READY, LOAD_STATES.FAILED]),
  [LOAD_STATES.READY]: new Set([LOAD_STATES.LOADING]),
  [LOAD_STATES.FAILED]: new Set([LOAD_STATES.LOADING]),
});

export function createInitialState() {
  return {
    loadState: LOAD_STATES.IDLE,
    refusalCode: null,
    houseId: null,
    goal: 'light',
    methodId: 'agent',
    step: 3,
    query: '',
    side: 'street',
    framing: 'house',
    zoomScale: 1.0,
  };
}

export function transitionLoad(state, nextLoadState, refusalCode = null) {
  const allowed = ALLOWED_TRANSITIONS[state.loadState];
  if (!allowed || !allowed.has(nextLoadState)) {
    throw new Error(`invalid_transition: ${state.loadState} -> ${nextLoadState}`);
  }
  return {
    ...state,
    loadState: nextLoadState,
    refusalCode: nextLoadState === LOAD_STATES.FAILED ? refusalCode : null,
  };
}

export function listMethodIds(data) {
  const seen = new Set();
  const ids = [];
  for (const m of data.methods || []) {
    if (!seen.has(m.id)) {
      seen.add(m.id);
      ids.push(m.id);
    }
  }
  return ids;
}

export function findJob(house, goal) {
  return (house?.jobs || []).find((j) => j.goal === goal) || house?.jobs?.[0] || null;
}

export function resolveStepState(house, goal, methodId, stepIndex) {
  const job = findJob(house, goal);
  const run = job?.runs?.[methodId] || null;
  const steps = run?.steps || [];
  const clamped = Math.max(0, Math.min(stepIndex, steps.length));

  let bestProject = house.base.project;
  let bestResult = house.base.result;
  let bestStepIdx = 0;

  for (let i = 0; i < clamped; i++) {
    const s = steps[i];
    if (s && s.accepted) {
      if (s.project) bestProject = s.project;
      if (s.result) bestResult = s.result;
      bestStepIdx = i + 1;
    }
  }

  if (clamped === 0 || !steps[clamped - 1]) {
    return {
      stepIndex: 0,
      step: null,
      run,
      outcome: STEP_OUTCOMES.BASE,
      reverted: false,
      bestStepIdx: 0,
      score: 0,
      project: house.base.project,
      result: house.base.result,
    };
  }

  const current = steps[clamped - 1];
  const outcome = classifyStepOutcome(current);
  const reverted = !current.accepted;
  return {
    stepIndex: clamped,
    step: current,
    run,
    outcome,
    reverted,
    bestStepIdx,
    score: Number(current.score ?? 0),
    project: reverted ? bestProject : (current.project || bestProject),
    result: reverted ? bestResult : (current.result || bestResult),
  };
}

export function summarizeRun(house, goal, methodId) {
  const job = findJob(house, goal);
  const run = job?.runs?.[methodId] || null;
  const steps = run?.steps || [];
  const acceptedCount = steps.filter((s) => s.accepted).length;
  const refusedCount = steps.filter((s) => !s.ok).length;
  const finalState = resolveStepState(house, goal, methodId, steps.length);
  const finalScore = Number(run?.score ?? finalState.score ?? 0);
  return {
    run,
    goalMatched: run ? run.goal === goal : false,
    stepsCount: steps.length,
    acceptedCount,
    refusedCount,
    finalScore,
    result: finalState.result,
  };
}

export function describeLossVsOracle(house, goal, methodId) {
  if (methodId === 'oracle') return { behindOracle: false, gap: 0, oracleScore: 0 };
  const job = findJob(house, goal);
  const mRun = job?.runs?.[methodId];
  const oRun = job?.runs?.oracle;
  if (!mRun || !oRun) return { behindOracle: false, gap: 0, oracleScore: 0 };
  const gap = Number((oRun.score - mRun.score).toFixed(2));
  return { behindOracle: gap > 1e-4, gap: Math.max(0, gap), oracleScore: oRun.score };
}

export function detectPrecisionMode(pathname = '', precision = null) {
  if (precision === 'reference' || precision === 'int8') return precision;
  return String(pathname).split('/').includes('reference') ? 'reference' : 'int8';
}

export function buildPrecisionHref(precisionLink, hash = '') {
  if (typeof precisionLink !== 'string' || !precisionLink.trim()) return null;
  const base = precisionLink.trim().split('#')[0];
  return `${base}${hash || ''}`;
}

export function defaultSideForGoal(goal) {
  return goal === 'garden' ? 'garden' : 'street';
}

export function formatDecisionDetail(step) {
  if (!step) return '';
  if (!step.ok) {
    return `Причина отказа: ${step.reason || 'нарушение проверки'}.`;
  }
  if (step.accepted) {
    const score = Number(step.score ?? 0);
    const sign = score > 0 ? '+' : '';
    return `Результат сохранён: ${sign}${score.toFixed(1)}% по цели клиента.`;
  }
  return 'Проба не улучшила результат. Остался прежний вариант.';
}

export function detectGalleryMode(data) {
  if (data?.panel === 'fine') return 'fine';
  const methods = listMethodIds(data);
  if (!methods.includes('agent') && methods.includes('blind')) return 'transfer';
  return 'main';
}

export function isBlindOnlyMode(data) {
  return detectGalleryMode(data) !== 'main';
}

export function buildPanelLinks(mode) {
  if (mode === 'transfer') {
    return [
      { mode: 'main', label: 'Основной опыт', href: '../' },
      { mode: 'transfer', label: 'Ещё 36 домов', href: './' },
      { mode: 'fine', label: 'Мелкие сдвиги', href: '../fine/' },
    ];
  }
  if (mode === 'fine') {
    return [
      { mode: 'main', label: 'Основной опыт', href: '../' },
      { mode: 'transfer', label: 'Ещё 36 домов', href: '../transfer/' },
      { mode: 'fine', label: 'Мелкие сдвиги', href: './' },
    ];
  }
  return [
    { mode: 'main', label: 'Основной опыт', href: './' },
    { mode: 'transfer', label: 'Ещё 36 домов', href: 'transfer/' },
    { mode: 'fine', label: 'Мелкие сдвиги', href: 'fine/' },
  ];
}

function hasThreePositiveDistinctBlind(house) {
  const jobs = house?.jobs || [];
  if (jobs.length < 3) return false;
  const fixedSet = new Set();
  for (const job of jobs) {
    const run = job.runs?.blind;
    if (!run || !(Number(run.score) > 1e-6)) return false;
    const finalState = resolveStepState(house, job.goal, 'blind', run.steps?.length || 0);
    fixedSet.add(JSON.stringify(finalState.project?.input?.fixed ?? null));
  }
  return fixedSet.size === 3;
}

export function pickDefaultSelection(data) {
  const mode = detectGalleryMode(data);
  const methods = listMethodIds(data);
  const primary = methods.includes('agent') ? 'agent' : (methods.includes('blind') ? 'blind' : (methods[0] || 'blind'));
  if (mode !== 'main' && methods.includes('blind')) {
    for (const h of data.houses) {
      if (hasThreePositiveDistinctBlind(h)) {
        const gJob = h.jobs.find((j) => j.goal === 'garden') || h.jobs[0];
        const stepsLen = gJob?.runs?.blind?.steps?.length || 0;
        return { houseId: h.id, goal: gJob.goal, methodId: 'blind', step: stepsLen };
      }
    }
  }
  for (const h of data.houses) {
    for (const j of h.jobs) {
      const s = summarizeRun(h, j.goal, primary);
      if (s.acceptedCount > 0 && s.refusedCount > 0) {
        return { houseId: h.id, goal: j.goal, methodId: primary, step: s.stepsCount };
      }
    }
  }
  const firstHouse = data.houses[0];
  const firstJob = firstHouse?.jobs?.[0];
  const len = firstJob?.runs?.[primary]?.steps?.length || 0;
  return { houseId: firstHouse?.id || null, goal: firstJob?.goal || 'light', methodId: primary, step: len };
}

export function parseHash(hash, data) {
  const clean = (hash || '').replace(/^#/, '').trim();
  if (!clean) return null;
  const parts = clean.split('/');
  const houseId = decodeURIComponent(parts[0] || '');
  const house = data.houses.find((h) => h.id === houseId);
  if (!house) return null;

  const rawGoal = parts[1] ? decodeURIComponent(parts[1]) : null;
  const goal = rawGoal && GOAL_IDS.has(rawGoal) ? rawGoal : (house.jobs[0]?.goal || 'light');
  const job = findJob(house, goal);
  const methods = listMethodIds(data);
  const rawMethod = parts[2] ? decodeURIComponent(parts[2]) : null;
  const methodId = rawMethod && (methods.includes(rawMethod) || job?.runs?.[rawMethod])
    ? rawMethod
    : (methods.includes('agent') ? 'agent' : methods[0]);

  const maxStep = job?.runs?.[methodId]?.steps?.length || 0;
  const rawStep = parts[3] !== undefined ? Number(parts[3]) : maxStep;
  const step = Number.isInteger(rawStep) ? Math.max(0, Math.min(rawStep, maxStep)) : maxStep;
  return { houseId, goal, methodId, step };
}

export function formatHash(houseId, goal, methodId, step) {
  return `#${encodeURIComponent(houseId)}/${encodeURIComponent(goal)}/${encodeURIComponent(methodId)}/${step}`;
}

export function buildPreviewProject(project, framing, zoomScale) {
  const mode = FRAMING_MODES[framing] || FRAMING_MODES.house;
  const cam = Array.isArray(project.camera) ? [...project.camera] : [0.8, 0.3, 1];
  const zoom = Math.min(6, Math.max(0.4, Number((mode.baseZoom * zoomScale).toFixed(3))));
  return {
    ...project,
    focus: mode.focus,
    camera: [cam[0], cam[1], zoom],
  };
}

export function buildStudioHref(project, orbitQuery = '') {
  const encoded = encodeURIComponent(JSON.stringify(project));
  return `studio/index.html${orbitQuery}#gf25=${encoded}`;
}
