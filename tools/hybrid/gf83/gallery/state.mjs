import { ALL_MODE_IDS, FRAMING_MODES } from './schema.mjs';

export function createInitialState() {
  return {
    houseId: null,
    mode: 'flow',
    trialIdx: null,
    filter: 'all',
    query: '',
    side: 'street',
    framing: 'house',
    zoomScale: 1.0,
  };
}

function trialScore(house, idx) {
  const t = house?.trials?.[idx];
  if (!t || !t.ok) return { s: -Infinity, a: -Infinity, fields: Infinity, idx };
  return {
    s: Number.isFinite(Number(t.s)) ? Number(t.s) : -Infinity,
    a: Number.isFinite(Number(t.a)) ? Number(t.a) : -Infinity,
    fields: Array.isArray(t.fields) ? t.fields.length : Infinity,
    idx,
  };
}

export function isBetterTrial(a, b) {
  if (a.s !== b.s) return a.s > b.s;
  if (a.a !== b.a) return a.a > b.a;
  if (a.fields !== b.fields) return a.fields < b.fields;
  return a.idx < b.idx;
}

export function hasAgents(house) {
  if (!house?.agents || typeof house.agents !== 'object') return false;
  return ['solo', 'team', 'rules'].some((k) => Array.isArray(house.agents[k]) && house.agents[k].length > 0);
}

export function isAgentMode(mode) {
  return mode === 'solo' || mode === 'team' || mode === 'rules';
}

export function selectHouseState(state, house) {
  const nextMode = isAgentMode(state.mode) && !hasAgents(house) ? 'flow' : state.mode;
  return {
    ...state,
    houseId: house.id,
    mode: nextMode,
    trialIdx: null,
  };
}

export function pickBestAgentTrial(house, agentMode) {
  const steps = house?.agents?.[agentMode] || [];
  const candidates = new Set([0]);
  for (const st of steps) {
    if (Number.isInteger(st?.trial) && st.trial >= 0 && st.trial < (house?.trials?.length || 0)) {
      candidates.add(st.trial);
    }
  }
  let best = trialScore(house, 0);
  for (const idx of candidates) {
    const cur = trialScore(house, idx);
    if (isBetterTrial(cur, best)) best = cur;
  }
  return best.idx;
}

export function resolveModePick(house, mode) {
  if (mode === 'solo' || mode === 'team' || mode === 'rules') {
    return pickBestAgentTrial(house, mode);
  }
  const idx = house?.picks?.[mode];
  return Number.isInteger(idx) ? idx : 0;
}

export function beatsPick(house, betterMode, baseMode) {
  const b = trialScore(house, resolveModePick(house, betterMode));
  const s = trialScore(house, resolveModePick(house, baseMode));
  return isBetterTrial(b, s);
}

export function filterHouses(data, { filter, query }) {
  const q = (query || '').trim().toLowerCase();
  return (data?.houses || []).filter((h) => {
    if (q && !h.id.toLowerCase().includes(q)) return false;
    if (filter === 'flow_win') return beatsPick(h, 'flow', 'strict');
    if (filter === 'trim_win') return beatsPick(h, 'trim', 'flow');
    if (filter === 'color_win') return beatsPick(h, 'color', 'trim');
    if (filter === 'has_exception') return (h.trials || []).some((t) => t.ok && t.exception && t.exception !== 'none');
    if (filter === 'has_agents') return hasAgents(h);
    return true;
  });
}

export function pickDefaultSelection(data) {
  const houses = data?.houses || [];
  const flowWin = houses.find((h) => beatsPick(h, 'flow', 'strict'));
  if (flowWin) return { houseId: flowWin.id, mode: 'flow' };
  const first = houses[0];
  return { houseId: first?.id || null, mode: 'flow' };
}

export function parseHash(hash, data) {
  const clean = (hash || '').replace(/^#/, '').trim();
  if (!clean) return null;
  const parts = clean.split('/');
  const houseId = decodeURIComponent(parts[0] || '');
  const house = (data?.houses || []).find((h) => h.id === houseId);
  if (!house) return null;
  const rawMode = parts[1] ? decodeURIComponent(parts[1]) : 'flow';
  const mode = ALL_MODE_IDS.has(rawMode) ? rawMode : 'flow';
  return { houseId: house.id, mode };
}

export function formatHash(houseId, mode) {
  return `#${encodeURIComponent(houseId)}/${encodeURIComponent(mode)}`;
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
