import { FRAMING_MODES, METHOD_IDS } from './schema.mjs';

export function createInitialState() {
  return {
    houseId: null,
    jobId: 'roof',
    methodId: 'customer',
    trialIdx: null,
    query: '',
    side: 'street',
    framing: 'house',
    zoomScale: 1.0,
  };
}

export function pickDefaultSelection(data) {
  const first = data?.houses?.[0];
  const job = first?.jobs?.[0];
  return {
    houseId: first?.id || null,
    jobId: job?.id || 'roof',
    methodId: 'customer',
  };
}

export function parseHash(hash, data) {
  const clean = (hash || '').replace(/^#/, '').trim();
  if (!clean) return null;
  const parts = clean.split('/');
  const houseId = decodeURIComponent(parts[0] || '');
  const house = (data?.houses || []).find((h) => h.id === houseId);
  if (!house) return null;

  const rawJob = parts[1] ? decodeURIComponent(parts[1]) : null;
  const job = house.jobs.find((j) => j.id === rawJob) || house.jobs[0];
  const rawMethod = parts[2] ? decodeURIComponent(parts[2]) : null;
  const methodId = rawMethod && METHOD_IDS.has(rawMethod) ? rawMethod : 'customer';
  return { houseId: house.id, jobId: job.id, methodId };
}

export function formatHash(houseId, jobId, methodId) {
  return `#${encodeURIComponent(houseId)}/${encodeURIComponent(jobId)}/${encodeURIComponent(methodId)}`;
}

export function defaultCameraForJob(jobId) {
  if (jobId === 'garden') return { framing: 'plot', side: 'garden' };
  return { framing: 'house', side: 'street' };
}

export function formatIssuesLabels(trial) {
  const labels = (trial?.issues || []).map((i) => i?.label).filter(Boolean);
  return labels.length ? labels.join(', ') : 'отказ проверки';
}

export function resolveTrialForView(job, trialIdx) {
  const trials = job?.trials || [];
  const idx = Number.isInteger(trialIdx) && trialIdx >= 0 && trialIdx < trials.length ? trialIdx : 0;
  const trial = trials[idx] || trials[0];
  if (!trial || !trial.ok) {
    return {
      trialIdx: idx,
      displayTrialIdx: 0,
      trial,
      isRefusal: true,
      patch: null,
    };
  }
  return {
    trialIdx: idx,
    displayTrialIdx: idx,
    trial,
    isRefusal: false,
    patch: trial.patch || null,
  };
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
