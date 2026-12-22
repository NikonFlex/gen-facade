import { FRAMING_MODES, STEP_OUTCOMES, classifyStepOutcome } from './schema.mjs';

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
  for (const h of data.houses || []) {
    for (const id of Object.keys(h.runs || {})) {
      if (!seen.has(id)) {
        seen.add(id);
        ids.push(id);
      }
    }
  }
  return ids;
}

export function resolveStepState(house, methodId, stepIndex) {
  const steps = house.runs?.[methodId] || [];
  const clamped = Math.max(0, Math.min(stepIndex, steps.length));
  let bestProject = house.base.project;
  let bestStepIdx = 0;

  for (let i = 0; i < clamped; i++) {
    const s = steps[i];
    if (s && s.project) {
      bestProject = s.project;
      bestStepIdx = i + 1;
    }
  }

  if (clamped === 0) {
    return {
      stepIndex: 0,
      step: null,
      outcome: STEP_OUTCOMES.BASE,
      reverted: false,
      bestStepIdx: 0,
      lux: house.base.lux,
      rays: house.base.rays,
      score: house.base.score,
      project: house.base.project,
    };
  }

  const current = steps[clamped - 1];
  const outcome = classifyStepOutcome(current);
  const reverted = !current.accepted;
  return {
    stepIndex: clamped,
    step: current,
    outcome,
    reverted,
    bestStepIdx,
    lux: current.lux,
    rays: current.rays,
    score: current.score,
    project: current.project || bestProject,
  };
}

export function summarizeRun(house, methodId) {
  const steps = house.runs?.[methodId] || [];
  const acceptedCount = steps.filter((s) => s.accepted).length;
  const refusedCount = steps.filter((s) => !s.ok).length;
  const finalState = resolveStepState(house, methodId, steps.length);
  return {
    stepsCount: steps.length,
    acceptedCount,
    refusedCount,
    finalLux: finalState.lux,
    finalRays: finalState.rays,
    finalScore: finalState.score,
    deltaLux: Number((finalState.lux - house.base.lux).toFixed(2)),
    deltaRays: Number((finalState.rays - house.base.rays).toFixed(2)),
    deltaScore: Number((finalState.score - house.base.score).toFixed(2)),
  };
}

export function pickDefaultSelection(data) {
  const methods = listMethodIds(data);
  const primary = methods.includes('agent') ? 'agent' : (methods[0] || 'agent');

  // Prefer a house where the primary method has BOTH an accepted edit AND a refusal
  for (const h of data.houses) {
    const summary = summarizeRun(h, primary);
    if (summary.acceptedCount > 0 && summary.refusedCount > 0) {
      return { houseId: h.id, methodId: primary, step: summary.stepsCount };
    }
  }
  for (const h of data.houses) {
    const summary = summarizeRun(h, primary);
    if (summary.acceptedCount > 0) {
      return { houseId: h.id, methodId: primary, step: summary.stepsCount };
    }
  }
  const first = data.houses[0];
  const len = first?.runs?.[primary]?.length || 0;
  return { houseId: first?.id || null, methodId: primary, step: len };
}

export function parseHash(hash, data) {
  const clean = (hash || '').replace(/^#/, '').trim();
  if (!clean) return null;
  const parts = clean.split('/');
  const houseId = decodeURIComponent(parts[0] || '');
  const house = data.houses.find((h) => h.id === houseId);
  if (!house) return null;

  const methods = listMethodIds(data);
  const rawMethod = parts[1] ? decodeURIComponent(parts[1]) : null;
  const methodId = rawMethod && (methods.includes(rawMethod) || house.runs?.[rawMethod])
    ? rawMethod
    : (methods.includes('agent') ? 'agent' : methods[0]);

  const maxStep = house.runs?.[methodId]?.length || 0;
  const rawStep = parts[2] !== undefined ? Number(parts[2]) : maxStep;
  const step = Number.isInteger(rawStep) ? Math.max(0, Math.min(rawStep, maxStep)) : maxStep;
  return { houseId, methodId, step };
}

export function formatHash(houseId, methodId, step) {
  return `#${encodeURIComponent(houseId)}/${encodeURIComponent(methodId)}/${step}`;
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

export function describeBlindComparison(house, methodId, stepIndex) {
  if (methodId !== 'agent' || stepIndex < 2) return null;
  const agentSteps = house?.runs?.agent || [];
  const blindSteps = house?.runs?.blind || [];
  const aStep = agentSteps[stepIndex - 1];
  const bStep = blindSteps[stepIndex - 1];
  if (!aStep || !bStep) return null;

  let sameHistory = true;
  for (let i = 0; i < stepIndex - 1; i++) {
    if (agentSteps[i]?.action !== blindSteps[i]?.action) {
      sameHistory = false;
      break;
    }
  }

  const sameChoice = aStep.action === bStep.action;
  const bDesc = `#${bStep.action} · ${bStep.label}`;
  let text;
  if (sameChoice) {
    text = sameHistory
      ? `Тот же выбор (${bDesc})`
      : `Тот же выбор (${bDesc}), но в отдельной ветке после другого предыдущего шага`;
  } else {
    text = sameHistory
      ? `Выбрала бы ${bDesc}`
      : `В параллельной ветке выбрала ${bDesc} (отдельная ветка после разных прошлых шагов)`;
  }

  return { sameChoice, sameHistory, blindAction: bStep.action, blindLabel: bStep.label, text };
}
