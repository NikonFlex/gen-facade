import { FRAMING_MODES, GOAL_IDS } from './schema.mjs';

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
    goal: 'balance',
    filter: 'all',
    sort: 'order',
    query: '',
    houseId: null,
    compareMethod: null,
    layout: 'triple',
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

export function computeComparison(house, goal, network, compareMethod) {
  const goalData = house.goals[goal] || {};
  const net = goalData[network] || { action: 0, score: 0, ok: true, attempts: [] };
  const prog = goalData[compareMethod] || { action: 0, score: 0, ok: true, attempts: [] };
  const oracle = goalData.oracle || null;
  const diff = Number((net.score - prog.score).toFixed(3));
  let winner = 'tie';
  if (diff > 1e-6) winner = 'network';
  else if (diff < -1e-6) winner = 'programmatic';
  const oracleGap = oracle ? Number((oracle.score - net.score).toFixed(3)) : 0;
  const differentActions = net.action !== prog.action;
  return { net, prog, oracle, diff, winner, oracleGap, differentActions };
}

function matchesFilter(house, cmp, filter) {
  if (filter === 'all') return true;
  if (filter === 'diff_result') return cmp.differentActions || cmp.winner !== 'tie';
  if (filter === 'net_win') return cmp.winner === 'network';
  if (filter === 'prog_win') return cmp.winner === 'programmatic';
  if (filter === 'improved') return cmp.net.score > 1e-6;
  if (filter === 'no_gain') return cmp.net.action === 0 || cmp.net.score <= 1e-6;
  if (filter === 'has_refusals') return house.refusalCount > 0;
  if (filter === 'oracle_gap') return cmp.oracleGap > 1e-6;
  return true;
}

function matchesQuery(house, query) {
  const q = query.trim().toLowerCase();
  if (!q) return true;
  const hay = `${house.id} ${house.card.label} ${house.card.scheme} ${house.card.roof}`.toLowerCase();
  return hay.includes(q);
}

export function filterHouses(manifest, opts) {
  const goal = opts.goal;
  const compareMethod = opts.compareMethod || manifest.strongestProgrammatic;
  const rows = manifest.houses
    .map((house, idx) => ({
      house,
      idx,
      cmp: computeComparison(house, goal, manifest.network, compareMethod),
    }))
    .filter(({ house, cmp }) => matchesFilter(house, cmp, opts.filter) && matchesQuery(house, opts.query || ''));

  if (opts.sort === 'net_diff') rows.sort((a, b) => b.cmp.diff - a.cmp.diff || a.idx - b.idx);
  else if (opts.sort === 'prog_diff') rows.sort((a, b) => a.cmp.diff - b.cmp.diff || a.idx - b.idx);
  else if (opts.sort === 'net_score') rows.sort((a, b) => b.cmp.net.score - a.cmp.net.score || a.idx - b.idx);
  else if (opts.sort === 'refusals') rows.sort((a, b) => b.house.refusalCount - a.house.refusalCount || a.idx - b.idx);
  return rows.map((r) => r.house);
}

export function countFilters(manifest, goal, compareMethod, filterList) {
  const counts = {};
  for (const f of filterList) {
    counts[f.id] = filterHouses(manifest, { goal, compareMethod, filter: f.id, sort: 'order', query: '' }).length;
  }
  return counts;
}

export function pickDefaultSelection(manifest) {
  const goals = ['balance', 'light', 'privacy'];
  const prog = manifest.strongestProgrammatic;
  for (const goal of goals) {
    for (const house of manifest.houses) {
      const cmp = computeComparison(house, goal, manifest.network, prog);
      if (cmp.differentActions && (cmp.net.action > 0 || cmp.prog.action > 0)) {
        return { houseId: house.id, goal };
      }
    }
  }
  for (const goal of goals) {
    for (const house of manifest.houses) {
      const cmp = computeComparison(house, goal, manifest.network, prog);
      if (cmp.winner !== 'tie') return { houseId: house.id, goal };
    }
  }
  return { houseId: manifest.houses[0]?.id || null, goal: 'balance' };
}

export function parseHash(hash, manifest) {
  const clean = (hash || '').replace(/^#/, '').trim();
  if (!clean) return null;
  const [rawId, rawGoal] = clean.split('/');
  const houseId = decodeURIComponent(rawId || '');
  if (!manifest.houses.some((h) => h.id === houseId)) return null;
  const goal = rawGoal && GOAL_IDS.has(rawGoal) ? rawGoal : null;
  return { houseId, goal };
}

export function formatHash(houseId, goal) {
  return `#${encodeURIComponent(houseId)}/${goal}`;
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
