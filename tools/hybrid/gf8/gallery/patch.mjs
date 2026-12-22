const SECTIONS = ['input', 'yard'];

function diffObject(baseObj, nextObj) {
  const b = baseObj && typeof baseObj === 'object' ? baseObj : {};
  const n = nextObj && typeof nextObj === 'object' ? nextObj : {};
  const set = {};
  const del = [];

  for (const key of Object.keys(b)) {
    if (!(key in n)) del.push(key);
  }
  for (const key of Object.keys(n)) {
    if (!(key in b) || JSON.stringify(b[key]) !== JSON.stringify(n[key])) {
      set[key] = structuredClone(n[key]);
    }
  }
  if (!Object.keys(set).length && !del.length) return null;
  return { set, del };
}

export function computePatch(baseProject, nextProject) {
  const patch = {};
  for (const section of SECTIONS) {
    const d = diffObject(baseProject?.[section], nextProject?.[section]);
    if (d) patch[section] = d;
  }
  return patch;
}

export function applyPatch(baseProject, patch) {
  const out = structuredClone(baseProject);
  if (!patch || typeof patch !== 'object') return out;
  for (const section of SECTIONS) {
    const delta = patch[section];
    if (!delta) continue;
    if (!out[section] || typeof out[section] !== 'object') out[section] = {};
    for (const key of delta.del || []) {
      delete out[section][key];
    }
    for (const [key, val] of Object.entries(delta.set || {})) {
      out[section][key] = structuredClone(val);
    }
  }
  return out;
}
