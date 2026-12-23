import assert from 'node:assert/strict';
import {mkdirSync, readdirSync, readFileSync} from 'node:fs';
import {dirname, join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {install} from '../gf821/install.mjs';

install();
const {generate} = await import('../fresh/synth/core.mjs');
const {catalog21} = await import('../fresh/synth/registry21.mjs');
const {expand} = await import('./catalogue.mjs');
const {lib} = await import('../gf88/scan.mjs');
const {save} = await import('../gf82/run.mjs');

export const TARGET_REASON = 'Изменился состав прежнего декора';

const LABELS = new Map(catalog21.map(([id, , , label]) => [id, label]));
const labelOf = code => LABELS.get(code) ?? `Код ${code}`;

function countParts(parts) {
 const map = new Map();
 for (const p of parts ?? []) {
  const wall = p.wall;
  const opening = p.opening === undefined || p.opening === null ? null : p.opening;
  const key = JSON.stringify([wall, opening, p.id]);
  const prev = map.get(key);
  if (prev) prev.count += 1;
  else map.set(key, {wall, opening, code: p.id, count: 1});
 }
 return map;
}

const byOrder = (a, b) =>
 a.wall - b.wall ||
 (a.opening ?? -1) - (b.opening ?? -1) ||
 a.code - b.code;

function formatItems(items, sign) {
 return items
  .map(it => {
   const where = it.opening === null ? `стена ${it.wall}` : `стена ${it.wall}, проём ${it.opening}`;
   return `${it.label} (${it.code}, ${where}, ${sign}${it.count})`;
  })
  .join('; ');
}

function logReasons(afterLog, changedItems) {
 if (!Array.isArray(afterLog) || !afterLog.length) return [];
 const pairs = new Set(changedItems.map(it => `${it.code}:${it.wall - 1}`));
 const codes = new Set(changedItems.map(it => it.code));
 const reasons = [];
 const seen = new Set();
 for (const entry of afterLog) {
  if (!entry || !codes.has(entry.id)) continue;
  const wallMatch = entry.wall === null || entry.wall === undefined || pairs.has(`${entry.id}:${entry.wall}`);
  if (!wallMatch) continue;
  if (entry.status !== 'skip' && (!entry.reason || entry.reason === 'Размещено')) continue;
  const text = `${entry.id}: ${entry.reason}`;
  if (!seen.has(text)) {
   seen.add(text);
   reasons.push(text);
  }
 }
 return reasons;
}

export function diffDecorParts(beforeDecor, afterDecor) {
 const beforeMap = countParts(beforeDecor?.parts);
 const afterMap = countParts(afterDecor?.parts);
 const keys = new Set([...beforeMap.keys(), ...afterMap.keys()]);
 const lost = [];
 const added = [];

 for (const key of keys) {
  const b = beforeMap.get(key);
  const a = afterMap.get(key);
  const delta = (a?.count ?? 0) - (b?.count ?? 0);
  if (delta === 0) continue;
  const meta = a ?? b;
  const entry = {
   wall: meta.wall + 1,
   opening: meta.opening === null ? null : meta.opening + 1,
   code: meta.code,
   label: labelOf(meta.code),
   count: Math.abs(delta),
  };
  if (delta < 0) lost.push(entry);
  else added.push(entry);
 }

 lost.sort(byOrder);
 added.sort(byOrder);

 const parts = [];
 if (lost.length) parts.push(`Уменьшилось: ${formatItems(lost, '−')}`);
 if (added.length) parts.push(`Добавилось: ${formatItems(added, '+')}`);
 const reasons = logReasons(afterDecor?.log, [...lost, ...added]);
 if (reasons.length) parts.push(`По логу: ${reasons.join('; ')}`);

 return {lost, added, note: parts.join('. ')};
}

export function diagnoseTrial({
 id,
 index,
 priorProject,
 changes,
 generateFn = input => generate(lib, structuredClone(input)),
}) {
 const before = generateFn(structuredClone(priorProject.input));
 const after = generateFn(structuredClone(expand(priorProject, changes).input));
 const {lost, added, note} = diffDecorParts(before.decor, after.decor);
 assert(lost.length > 0 || added.length > 0, `Пустая разница декора для ${id}#${index}`);
 return {id, index, lost, added, note};
}

export function diagnoseDirs({
 rows823Dir = 'outputs/gf823/rows',
 rows822Dir = 'outputs/gf822/rows',
 generateFn,
} = {}) {
 const files = readdirSync(rows823Dir)
  .filter(f => f.endsWith('.json'))
  .sort();
 const priorCache = new Map();
 const rows = [];

 for (const file of files) {
  const doc = JSON.parse(readFileSync(join(rows823Dir, file), 'utf8'));
  for (let index = 0; index < (doc.rows?.length ?? 0); index++) {
   const row = doc.rows[index];
   if (row.ok || row.reason !== TARGET_REASON) continue;
   if (!priorCache.has(doc.id)) {
    const prev = JSON.parse(readFileSync(join(rows822Dir, `${doc.id}.json`), 'utf8'));
    priorCache.set(doc.id, prev.project);
   }
   rows.push(
    diagnoseTrial({
     id: doc.id,
     index,
     priorProject: priorCache.get(doc.id),
     changes: row.changes,
     generateFn,
    }),
   );
  }
 }

 return {
  reason: TARGET_REASON,
  total: rows.length,
  houses: new Set(rows.map(r => r.id)).size,
  rows,
 };
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
 const outPath = 'outputs/gf823/details.json';
 const report = diagnoseDirs();
 mkdirSync(dirname(outPath), {recursive: true});
 save(outPath, report);
 console.log(outPath, report.total, report.houses);
}
