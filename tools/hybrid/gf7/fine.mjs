import {mkdirSync, renameSync, writeFileSync} from 'node:fs';
import {basename, dirname, resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {load} from '../fresh/world33/cases.mjs';
import {DEFAULT_SITE, loadHouse} from '../gf5/measure.mjs';
import {ACTIONS, measureHouseGf7} from './engine.mjs';

export const FINE_SHIFTS = [
 {id: 3, dShift: 5, label: 'Спальня (лучи): сдвиг +5 см'},
 {id: 4, dShift: -5, label: 'Спальня (лучи): сдвиг −5 см'},
 {id: 5, dShift: 10, label: 'Спальня (лучи): сдвиг +10 см'},
];

export function measureHouseGf7Fine(lib, house) {
 const saved = FINE_SHIFTS.map(({id}) => {
  const item = ACTIONS[id];
  return {id, dShift: item.dShift, label: item.label};
 });
 try {
  for (const {id, dShift, label} of FINE_SHIFTS) {
   ACTIONS[id].dShift = dShift;
   ACTIONS[id].label = label;
  }
  return measureHouseGf7(lib, house);
 } finally {
  for (const {id, dShift, label} of saved) {
   ACTIONS[id].dShift = dShift;
   ACTIONS[id].label = label;
  }
 }
}

function writeAtomic(path, data) {
 mkdirSync(dirname(path), {recursive: true});
 const tmp = `${path}.${process.pid}.tmp`;
 writeFileSync(tmp, `${JSON.stringify(data)}\n`);
 renameSync(tmp, path);
}

function runCli() {
 const [houseDir, outFile] = process.argv.slice(2);
 if (!houseDir || !outFile) {
  throw new TypeError('Usage: node tools/hybrid/gf7/fine.mjs <HOUSE_DIR> <OUTFILE>');
 }
 const dir = resolve(houseDir);
 const id = basename(dir);
 const {lib} = load(DEFAULT_SITE);
 const data = measureHouseGf7Fine(lib, loadHouse({id, dir}));
 writeAtomic(resolve(outFile), data);
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
 try {
  runCli();
 } catch (err) {
  process.stderr.write(`${err?.stack ?? err}\n`);
  process.exit(1);
 }
}
