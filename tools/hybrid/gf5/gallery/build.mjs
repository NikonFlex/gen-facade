import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import {
  classifyMethodRole,
  formatActionBodyRu,
  formatActionRu,
  pickStrongestProgrammatic,
  refusal,
  validateActions,
  validateGallery,
  validateIndex,
  validateRow,
} from './schema.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const DEFAULT_STUDIO = '/root/dev/gf40/outputs/final431/source/studio/index.html';
const MAX_SITE_BYTES = 35 * 1024 * 1024;
const STATIC_FILES = ['index.html', 'styles.css', 'schema.mjs', 'state.mjs', 'diffview.mjs', 'viewport.mjs', 'app.mjs'];

function readJson(filePath) {
  if (!fs.existsSync(filePath)) {
    throw refusal('missing_input', `file not found: ${filePath}`);
  }
  return JSON.parse(fs.readFileSync(filePath, 'utf8'));
}

function readOptionalCard(houseDir, houseId) {
  const cardPath = path.join(houseDir, 'card.json');
  if (!fs.existsSync(cardPath)) {
    return { label: houseId, scheme: '', floors: 1, area: 0, roof: '', plot: '', garden: '' };
  }
  const c = JSON.parse(fs.readFileSync(cardPath, 'utf8'));
  return {
    label: c.label || houseId,
    scheme: c.scheme || '',
    floors: c.floors ?? 1,
    area: c.area ?? 0,
    roof: c.roof || '',
    plot: c.plot || '',
    garden: c.garden || '',
  };
}

function summarizeBase(base) {
  return {
    living: Number(base.living),
    privateRays: Number(base.privateRays),
    light: Number(base.light ?? base.living),
    observers: Number(base.observers ?? base.privateRays),
    outlets: Number(base.outlets ?? 0),
  };
}

function summarizeTrials(row, actionsById) {
  const base = summarizeBase(row.base);
  return row.trials.map((t) => {
    const action = actionsById.get(t.action);
    const body = formatActionBodyRu(action || { id: t.action, living: 0, standard: 0, shift: 0 });
    const label = formatActionRu(action || { id: t.action, living: 0, standard: 0, shift: 0 });
    if (!t.ok) {
      return { action: t.action, body, label, ok: false, reason: t.reason || 'отказ проверки', ms: t.ms ?? 0 };
    }
    const r = summarizeBase(t.result);
    return {
      action: t.action,
      body,
      label,
      ok: true,
      ms: t.ms ?? 0,
      living: r.living,
      privateRays: r.privateRays,
      light: r.light,
      observers: r.observers,
      deltaLiving: Number((r.living - base.living).toFixed(2)),
      deltaRays: Number((r.privateRays - base.privateRays).toFixed(2)),
    };
  });
}

function buildEditedProject(applyFn, baseProject, action) {
  let edited;
  try {
    edited = applyFn(structuredClone(baseProject), action);
  } catch (err) {
    throw refusal('edit_failed', `action ${action.id}: ${err.message}`);
  }
  if (!edited || typeof edited !== 'object' || !edited.input) {
    throw refusal('edit_failed', `action ${action.id} returned invalid project`);
  }
  return {
    version: edited.version || baseProject.version || '2.5',
    input: edited.input,
    yard: edited.yard ?? structuredClone(baseProject.yard),
    camera: edited.camera ?? [...baseProject.camera],
    focus: typeof edited.focus === 'boolean' ? edited.focus : Boolean(baseProject.focus),
  };
}

function resolveCaseGoalEntry(c, trialsByAction, houseId) {
  const trial = c.action === 0 ? null : trialsByAction.get(c.action);
  if (c.action > 0 && (!trial || !trial.ok)) {
    throw refusal('invalid_schema', `${houseId}/${c.goal}/${c.method}: chosen action ${c.action} is not admissible`);
  }
  const attempts = Array.isArray(c.attempts) ? c.attempts : [];
  if (c.attempts !== undefined && c.action > 0 && !attempts.includes(c.action)) {
    throw refusal('invalid_schema', `${houseId}/${c.goal}/${c.method}: chosen action ${c.action} missing in attempts`);
  }
  const attemptDetails = attempts.map((aId) => {
    const t = trialsByAction.get(aId);
    return {
      action: aId,
      ok: Boolean(t?.ok),
      chosen: aId === c.action,
      reason: t?.ok ? null : (t?.reason || 'отказ проверки'),
    };
  });
  return {
    action: c.action,
    score: c.score,
    ok: true,
    reason: null,
    attempts,
    attemptDetails,
    deltaLiving: c.action === 0 ? 0 : trial.deltaLiving,
    deltaRays: c.action === 0 ? 0 : trial.deltaRays,
  };
}

function buildHouseBundle(houseId, houseDir, houseCases, ctx) {
  const baseProject = readJson(path.join(houseDir, 'project.json'));
  const row = validateRow(readJson(path.join(ctx.rowsDir, `${houseId}.json`)), houseId);
  const card = readOptionalCard(houseDir, houseId);
  const base = summarizeBase(row.base);
  const trials = summarizeTrials(row, ctx.actionsById);
  const trialsByAction = new Map(trials.map((t) => [t.action, t]));

  const neededActions = new Set([0]);
  const goals = { light: {}, privacy: {}, balance: {} };
  for (const c of houseCases) {
    neededActions.add(c.action);
    goals[c.goal][c.method] = resolveCaseGoalEntry(c, trialsByAction, houseId);
  }

  const projects = { '0': baseProject };
  for (const actionId of neededActions) {
    if (actionId === 0) continue;
    const action = ctx.actionsById.get(actionId);
    if (!action) throw refusal('invalid_schema', `unknown action ${actionId} for ${houseId}`);
    projects[String(actionId)] = buildEditedProject(ctx.applyFn, baseProject, action);
  }

  const refusalCount = trials.filter((t) => !t.ok).length;
  return {
    manifestEntry: { id: houseId, card, base, goals, refusalCount, trialCount: trials.length },
    bundle: { id: houseId, card, base, trials, goals, projects },
  };
}

function copyStaticAssets(outDir, studioPath) {
  if (!fs.existsSync(studioPath)) {
    throw refusal('missing_input', `studio file not found: ${studioPath}`);
  }
  fs.mkdirSync(path.join(outDir, 'studio'), { recursive: true });
  fs.mkdirSync(path.join(outDir, 'data/houses'), { recursive: true });
  fs.copyFileSync(studioPath, path.join(outDir, 'studio/index.html'));
  for (const name of STATIC_FILES) {
    fs.copyFileSync(path.join(HERE, name), path.join(outDir, name));
  }
}

function dirSizeBytes(dir) {
  let total = 0;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    total += entry.isDirectory() ? dirSizeBytes(full) : fs.statSync(full).size;
  }
  return total;
}

export async function buildGallery(options = {}) {
  const root = process.cwd();
  const galleryPath = path.resolve(root, options.gallery || 'outputs/gallery.json');
  const indexPath = path.resolve(root, options.index || 'outputs/index.json');
  const rowsDir = path.resolve(root, options.rows || 'outputs/rows');
  const actionsPath = path.resolve(root, options.actions || 'tools/hybrid/gf5/actions.json');
  const editPath = path.resolve(root, options.edit || 'tools/hybrid/gf5/edit.mjs');
  const studioPath = path.resolve(root, options.studio || DEFAULT_STUDIO);
  const outDir = path.resolve(root, options.out || 'outputs/site');

  const gallery = validateGallery(readJson(galleryPath));
  const index = validateIndex(readJson(indexPath));
  const actions = validateActions(readJson(actionsPath));
  if (!fs.existsSync(editPath)) {
    throw refusal('missing_input', `edit module not found: ${editPath}`);
  }
  const editMod = await import(pathToFileURL(editPath).href);
  if (typeof editMod.apply !== 'function') {
    throw refusal('invalid_schema', 'edit.mjs must export function apply(project, action)');
  }

  const indexById = new Map(index.map((item) => [item.id, item]));
  const actionsById = new Map(actions.map((a) => [a.id, a]));
  const casesByHouse = new Map();
  const caseMethods = new Set();
  for (const c of gallery.cases) {
    caseMethods.add(c.method);
    if (!casesByHouse.has(c.id)) casesByHouse.set(c.id, []);
    casesByHouse.get(c.id).push(c);
  }

  copyStaticAssets(outDir, studioPath);
  const ctx = { rowsDir, actionsById, applyFn: editMod.apply };
  const houses = [];
  for (const [houseId, houseCases] of casesByHouse.entries()) {
    const idxEntry = indexById.get(houseId);
    if (!idxEntry) throw refusal('missing_house', `house ${houseId} missing in index.json`);
    const { manifestEntry, bundle } = buildHouseBundle(houseId, idxEntry.dir, houseCases, ctx);
    houses.push(manifestEntry);
    fs.writeFileSync(path.join(outDir, 'data/houses', `${houseId}.json`), JSON.stringify(bundle));
  }

  const strongestProgrammatic = pickStrongestProgrammatic(gallery.methods, caseMethods, gallery.network);
  const methods = gallery.methods.map((m) => ({
    ...m,
    role: classifyMethodRole(m.method, gallery.network),
    hasCases: caseMethods.has(m.method),
    isStrongestProgrammatic: m.method === strongestProgrammatic,
  }));

  const manifest = {
    title: gallery.title,
    summary: gallery.summary,
    network: gallery.network,
    strongestProgrammatic,
    totalTasks: houses.length * 3,
    methods,
    actions: actions.map((a) => ({ ...a, body: formatActionBodyRu(a), label: formatActionRu(a) })),
    houses,
  };
  fs.writeFileSync(path.join(outDir, 'data/manifest.json'), JSON.stringify(manifest));

  const totalBytes = dirSizeBytes(outDir);
  if (totalBytes > MAX_SITE_BYTES) {
    throw refusal('invalid_schema', `site size ${totalBytes} exceeds 35MB budget`);
  }
  return { outDir, houseCount: houses.length, totalBytes, strongestProgrammatic };
}

function parseArgs(argv) {
  const opts = {};
  for (let i = 0; i < argv.length; i++) {
    const key = argv[i];
    if (key.startsWith('--') && i + 1 < argv.length) {
      opts[key.slice(2)] = argv[++i];
    }
  }
  return opts;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const report = await buildGallery(parseArgs(process.argv.slice(2)));
  const mb = (report.totalBytes / (1024 * 1024)).toFixed(2);
  console.log(`GF5 gallery built: ${report.outDir} (${report.houseCount} houses, ${mb} MB)`);
}
