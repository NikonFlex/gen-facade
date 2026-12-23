import assert from 'node:assert/strict';
import {join, resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {generate} from '../fresh/synth/core.mjs';
import {lib} from '../gf88/scan.mjs';
import {paint, read, root, save} from './scan.mjs';

const SHUTTER_ID = 47;
const MIN_GAP = 0.15;
const EPS = 1e-7;
const SPLITS = new Set(['train', 'main', 'repeat']);

const roundCoord = x => Math.round(x * 1e6);

function shutterKey(h, part) {
 const {wall, opening} = part;
 if (opening == null) return `${wall}|none`;
 const o = h.walls[wall].openings[opening];
 assert(o, `Нет проёма ${opening} на стене ${wall}`);
 const floor = 1 + Math.floor((o.b + 1e-6) / h.c.level);
 return `${wall}|${floor}|${roundCoord(o.u)}|${roundCoord(o.width)}|${roundCoord(o.b)}|${roundCoord(o.t)}`;
}

export function shutterGaps(h) {
 const gaps = new Map();
 for (const part of h.decor.parts) {
  if (part.id !== SHUTTER_ID) continue;
  const wallLen = h.walls[part.wall].length;
  const minEdge = Math.min(...part.points.map(([u]) => Math.min(u, wallLen - u)));
  const key = shutterKey(h, part);
  const prev = gaps.get(key);
  if (prev === undefined || minEdge < prev) gaps.set(key, minEdge);
 }
 return gaps;
}

export function checkShutters(before, after) {
 const baseGaps = shutterGaps(before);
 for (const [key, gap] of shutterGaps(after)) {
  if (gap >= MIN_GAP - EPS) continue;
  const oldGap = baseGaps.get(key);
  if (oldGap === undefined || oldGap > gap + EPS) return false;
 }
 return true;
}

function auditSplit(split) {
 const items = read(`${root}panel.json`)[split];
 let checked = 0;
 const denied = [];
 for (const item of items) {
  const project = read(join(item.dir, 'project.json'));
  const doc = read(`${root}${split}/${item.id}.json`);
  const before = generate(lib, structuredClone(project.input));
  for (const [idx, option] of doc.options.entries()) {
   for (const [material, outcome] of Object.entries(option.outcomes)) {
    if (!outcome.ok) continue;
    checked++;
    const after = generate(lib, paint(project, option.fixed, material).input);
    if (!checkShutters(before, after)) denied.push(`${item.id}/${idx}/${material}`);
   }
  }
 }
 return {checked, denied};
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
 const [split] = process.argv.slice(2);
 assert(SPLITS.has(split), 'Usage: node tools/hybrid/gf10/shutters.mjs <train|main|repeat>');
 const report = auditSplit(split);
 save(`${root}${split}-shutters.json`, report);
 console.log(JSON.stringify(report));
}
