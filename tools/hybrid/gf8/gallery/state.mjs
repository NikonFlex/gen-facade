import { FRAMING_MODES } from './schema.mjs';

export function createInitialState() {
  return {
    houseId: null,
    actionId: null,
    family: 'all',
    query: '',
    side: 'street',
    framing: 'house',
    zoomScale: 1.0,
  };
}

export function pickHouseForAction(data, actionId, preferredHouseId = null) {
  const houses = data?.houses || [];
  if (preferredHouseId) {
    const pref = houses.find((h) => h.id === preferredHouseId);
    const entry = pref?.entries?.[actionId];
    if (entry && entry.ok && entry.changed) return pref.id;
  }
  for (const h of houses) {
    const entry = h.entries?.[actionId];
    if (entry && entry.ok && entry.changed) return h.id;
  }
  for (const h of houses) {
    const entry = h.entries?.[actionId];
    if (entry && entry.reason) return h.id;
  }
  return houses[0]?.id || null;
}

export function pickDefaultSelection(data) {
  const actions = data?.actions || [];
  const hasTheme7 = actions.some((a) => a.id === 'theme_7');
  if (hasTheme7) {
    const houseId = pickHouseForAction(data, 'theme_7');
    if (houseId) return { houseId, actionId: 'theme_7' };
  }
  const firstWorking = actions.find((a) => (a.coverage ?? 0) > 0) || actions[0];
  const actionId = firstWorking?.id || null;
  const houseId = actionId ? pickHouseForAction(data, actionId) : (data?.houses?.[0]?.id || null);
  return { houseId, actionId };
}

export function parseHash(hash, data) {
  const clean = (hash || '').replace(/^#/, '').trim();
  if (!clean) return null;
  const parts = clean.split('/');
  const houseId = decodeURIComponent(parts[0] || '');
  const actionId = parts[1] ? decodeURIComponent(parts[1]) : null;
  const hasHouse = (data?.houses || []).some((h) => h.id === houseId);
  if (!hasHouse) return null;
  const validAction = actionId && (data?.actions || []).some((a) => a.id === actionId)
    ? actionId
    : pickDefaultSelection(data).actionId;
  return { houseId, actionId: validAction };
}

export function formatHash(houseId, actionId) {
  return `#${encodeURIComponent(houseId)}/${encodeURIComponent(actionId)}`;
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
