import {mkdirSync, readFileSync, renameSync, writeFileSync} from 'node:fs';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {gardenArea} from '../gf7/engine.mjs';

const DEFAULT_GF8_ROWS = 'outputs/gf8/rows';
const DEFAULT_GF8_PAIRS = 'outputs/gf8/pairs';
const DEFAULT_GF7_FINE_ROWS = 'outputs/gf7/fine/rows';
const DEFAULT_OUT = 'outputs/gf8/verification.json';
const GAIN_EPS = 1e-6;

const GF7_NONSHIFT_IDS = new Set([0, 1, 2, 6, 7, 8]);
const GF8_AXIAL_3 = new Set([
 'window_bedroom_shift+5',
 'window_bedroom_shift-5',
 'window_bedroom_shift+10',
]);

export const MENU_NAMES = [
 'gf7_fine_9',
 'gf7_nonshift_plus_axial_3',
 'gf7_nonshift_plus_axial_8',
 'union_gf7_9_gf8_17',
];

function writeJsonAtomic(filePath, payload) {
 mkdirSync(dirname(filePath), {recursive: true});
 const tmp = `${filePath}.${process.pid}.tmp`;
 writeFileSync(tmp, `${JSON.stringify(payload, null, 2)}\n`, 'utf8');
 renameSync(tmp, filePath);
}

const pctGrowth = (base, val) => (base > 0 ? (100 * (val - base)) / base : 0);
const pctDrop = (base, val) => (base > 0 ? (100 * (base - val)) / base : 0);

function geomKey(project) {
 const fixed = project?.input?.fixed;
 if (!Array.isArray(fixed)) throw new TypeError('Проект должен содержать массив input.fixed');
 return JSON.stringify(
  fixed.map(row => row.map(o => [o.kind, o.u, o.b, o.t, o.width, o.panes])),
 );
}

export function hasThreeDistinct(lightKeys, privacyKeys, gardenKeys) {
 const ls = [...new Set(lightKeys)];
 const ps = [...new Set(privacyKeys)];
 const gs = [...new Set(gardenKeys)];
 for (const l of ls) {
  for (const p of ps) {
   if (p === l) continue;
   for (const g of gs) {
    if (g !== l && g !== p) return true;
   }
  }
 }
 return false;
}

function addedDecorCodes(baseApplied, singleApplied) {
 const baseSet = new Set(Array.isArray(baseApplied) ? baseApplied : []);
 if (!Array.isArray(singleApplied)) return [];
 return singleApplied.filter(id => !baseSet.has(id));
}

function checkDirection(dir, dirName, ctx) {
 if (!dir || dir.ok !== true) return `${dirName} не ok`;
 if (!dir.hash) return `${dirName} пустой hash`;
 if (dir.hash === ctx.baseHash) return `${dirName} hash совпадает с базой`;
 if (dir.hash === ctx.hashA || dir.hash === ctx.hashB) {
  return `${dirName} hash совпадает с одиночной правкой`;
 }
 if (ctx.decorAdded.length) {
  const appliedSet = new Set(Array.isArray(dir.signals?.applied) ? dir.signals.applied : []);
  const lost = ctx.decorAdded.filter(id => !appliedSet.has(id));
  if (lost.length) return `${dirName} потерян decor код: ${lost.join(', ')}`;
 }
 return null;
}

export function verifyPairsForHouse(rowsData, pairsData) {
 const houseId = rowsData.id;
 const violations = [];
 const baseHash = rowsData.base?.hash;
 if (!baseHash || pairsData.baseHash !== baseHash) {
  violations.push({house: houseId, pair: '*', reason: 'baseHash не совпадает со строкой rows'});
  return {checked: 0, compatible: 0, violations};
 }
 const rowById = new Map((rowsData.rows ?? []).map(r => [r.id, r]));
 let checked = 0;
 let compatible = 0;
 for (const pair of pairsData.pairs ?? []) {
  checked++;
  if (!pair.compatible) continue;
  compatible++;
  const rowA = rowById.get(pair.actionA);
  const rowB = rowById.get(pair.actionB);
  const pairLabel = (pair.families ?? []).join('+');
  if (!rowA || !rowB) {
   violations.push({house: houseId, pair: pairLabel, reason: 'не найдены одиночные строки'});
   continue;
  }
  const decorRow = rowA.family === 'decor' ? rowA : rowB.family === 'decor' ? rowB : null;
  const decorAdded = decorRow
   ? addedDecorCodes(rowsData.base.signals?.applied, decorRow.signals?.applied)
   : [];
  const ctx = {baseHash, hashA: rowA.hash, hashB: rowB.hash, decorAdded};
  for (const [name, obj] of [['AB', pair.ab], ['BA', pair.ba]]) {
   const err = checkDirection(obj, name, ctx);
   if (err) violations.push({house: houseId, pair: pairLabel, reason: err});
  }
 }
 return {checked, compatible, violations};
}

function addCandidate(menuState, key, gains) {
 if (gains.light > GAIN_EPS) menuState.light.push(key);
 if (gains.privacy > GAIN_EPS) menuState.privacy.push(key);
 if (gains.garden > GAIN_EPS) menuState.garden.push(key);
}

export function reachabilityForHouse(gf7Row, gf8Row, actions, applyAction) {
 const baseProj = gf7Row.base.project;
 const baseLiving = Number(gf7Row.base.result.living);
 const baseRays = Number(gf7Row.base.result.privateRays);
 const baseGarden = gardenArea(baseProj);

 const states = Object.fromEntries(MENU_NAMES.map(name => [name, {light: [], privacy: [], garden: []}]));

 for (const trial of gf7Row.trials ?? []) {
  if (!trial.ok || !trial.project || !trial.result) continue;
  const key = geomKey(trial.project);
  const gains = {
   light: pctGrowth(baseLiving, Number(trial.result.living)),
   privacy: pctDrop(baseRays, Number(trial.result.privateRays)),
   garden: pctGrowth(baseGarden, gardenArea(trial.project)),
  };
  addCandidate(states.gf7_fine_9, key, gains);
  addCandidate(states.union_gf7_9_gf8_17, key, gains);
  if (GF7_NONSHIFT_IDS.has(trial.id)) {
   addCandidate(states.gf7_nonshift_plus_axial_3, key, gains);
   addCandidate(states.gf7_nonshift_plus_axial_8, key, gains);
  }
 }

 const actionById = new Map(actions.map(a => [a.id, a]));
 for (const row of gf8Row.rows ?? []) {
  if (row.family !== 'window' || row.ok !== true || row.changed !== true) continue;
  const action = actionById.get(row.id);
  if (!action) throw new TypeError(`Не найдено window-действие: ${String(row.id)}`);
  const nextProj = applyAction(structuredClone(baseProj), action);
  const key = geomKey(nextProj);
  const gains = {
   light: pctGrowth(baseLiving, Number(row.signals.living)),
   privacy: pctDrop(baseRays, Number(row.signals.privateRays)),
   garden: pctGrowth(baseGarden, gardenArea(nextProj)),
  };
  addCandidate(states.union_gf7_9_gf8_17, key, gains);
  if (row.id.startsWith('window_bedroom_shift')) {
   addCandidate(states.gf7_nonshift_plus_axial_8, key, gains);
   if (GF8_AXIAL_3.has(row.id)) {
    addCandidate(states.gf7_nonshift_plus_axial_3, key, gains);
   }
  }
 }

 const out = {};
 for (const name of MENU_NAMES) {
  const s = states[name];
  out[name] = hasThreeDistinct(s.light, s.privacy, s.garden);
 }
 return out;
}

function defaultHouseIds() {
 return Array.from({length: 48}, (_, i) => `h${String(i + 1).padStart(2, '0')}`);
}

async function runCli() {
 const {ACTIONS, applyAction} = await import('./actions.mjs');
 const rowsDir = resolve(process.cwd(), DEFAULT_GF8_ROWS);
 const pairsDir = resolve(process.cwd(), DEFAULT_GF8_PAIRS);
 const gf7Dir = resolve(process.cwd(), DEFAULT_GF7_FINE_ROWS);
 const outPath = resolve(process.cwd(), DEFAULT_OUT);
 const ids = defaultHouseIds();

 let pairsChecked = 0;
 let pairsCompat = 0;
 const violations = [];
 const menuIds = Object.fromEntries(MENU_NAMES.map(name => [name, []]));

 for (const id of ids) {
  const rowsData = JSON.parse(readFileSync(join(rowsDir, `${id}.json`), 'utf8'));
  const pairsData = JSON.parse(readFileSync(join(pairsDir, `${id}.json`), 'utf8'));
  const gf7Row = JSON.parse(readFileSync(join(gf7Dir, `${id}.json`), 'utf8'));
  const pCheck = verifyPairsForHouse(rowsData, pairsData);
  pairsChecked += pCheck.checked;
  pairsCompat += pCheck.compatible;
  violations.push(...pCheck.violations);
  const reach = reachabilityForHouse(gf7Row, rowsData, ACTIONS, applyAction);
  for (const name of MENU_NAMES) {
   if (reach[name]) menuIds[name].push(id);
  }
 }

 const menus = Object.fromEntries(
  MENU_NAMES.map(name => [name, {count: menuIds[name].length, ids: menuIds[name]}]),
 );
 const report = {
  houses_checked: ids.length,
  pairs: {checked: pairsChecked, compatible: pairsCompat, violations},
  menus,
 };
 writeJsonAtomic(outPath, report);
 process.stdout.write(
  `pairs: compatible=${pairsCompat}/${pairsChecked}, violations=${violations.length}\n`,
 );
 for (const name of MENU_NAMES) {
  process.stdout.write(`${name}: ${menus[name].count} [${menus[name].ids.join(', ')}]\n`);
 }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
 runCli().catch(err => {
  process.stderr.write(`${err?.stack ?? err}\n`);
  process.exit(1);
 });
}
