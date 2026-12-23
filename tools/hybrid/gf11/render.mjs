import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {copyFileSync, existsSync, mkdirSync, readFileSync, renameSync, writeFileSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {elevation21, generate, sheet} from '../fresh/synth/core.mjs';
import {lib} from '../gf88/scan.mjs';
import {measure} from './measure.mjs';

export const ROOT = 'outputs/gf11/';
export const WEB = `${ROOT}gallery/`;

const ASSETS = ['index.html', 'style.css', 'view.js'];
const ASSETS_DEFAULT = fileURLToPath(new URL('./', import.meta.url));
const sha256 = payload => createHash('sha256').update(payload).digest('hex');
const readJson = (rootDir, file) => JSON.parse(readFileSync(join(rootDir, file), 'utf8'));

function saveJson(rootDir, file, value) {
 const path = join(rootDir, file);
 assert(!existsSync(path));
 writeFileSync(`${path}.part`, JSON.stringify(value), {flag: 'wx'});
 renameSync(`${path}.part`, path);
}

function renderCard(houseId, doc, card, replay, state) {
 const opt = doc.options[card.index];
 assert(opt && opt.result?.ok === true, `Вариант ${houseId}/${card.index} не измерим`);
 assert(Number.isInteger(card.wall) && card.wall >= 0, `Неверная стена ${card.wall}`);
 if (replay && !state.replayed.has(card.index)) {
  const actual = measure(lib, doc.scene, opt.fixed);
  assert.deepEqual(actual, opt.result, `Несовпадение measure для ${houseId}/${card.index}`);
  state.replayed.add(card.index);
 }
 if (!state.built.has(card.index)) {
  const input = {...structuredClone(doc.scene.input), fixed: structuredClone(opt.fixed)};
  const h = generate(lib, input);
  const sheetSvg = sheet(h);
  assert.equal(sha256(sheetSvg), opt.result.hash, `Несовпадение hash для ${houseId}/${card.index}`);
  state.built.set(card.index, {h, sheetSvg, hash: opt.result.hash});
 }
 const {h, sheetSvg, hash} = state.built.get(card.index);
 if (!state.sheets.has(hash)) {
  const rel = `houses/${houseId}-${state.sheets.size}-sheet.svg`;
  writeFileSync(join(state.webDir, rel), sheetSvg);
  state.sheets.set(hash, rel);
  state.drawn++;
 }
 const wallKey = `${hash}:${card.wall}`;
 if (!state.walls.has(wallKey)) {
  assert(card.wall < h.walls.length, `Стена ${card.wall} вне диапазона`);
  const rel = `houses/${houseId}-${state.sheets.get(hash).split('-').at(-2)}-w${card.wall}.svg`;
  writeFileSync(join(state.webDir, rel), elevation21(h, h.walls[card.wall]));
  state.walls.set(wallKey, rel);
  state.drawn++;
 }
 return {...card, views: {wall: state.walls.get(wallKey), sheet: state.sheets.get(hash)}};
}

export function renderHouse(entry, doc, replay, options = {}) {
 assert.equal(doc.id, entry.id, `Несовпадение id: ${doc.id} !== ${entry.id}`);
 const webDir = options.webDir ?? WEB;
 const state = {webDir, built: new Map(), sheets: new Map(), walls: new Map(), replayed: new Set(), drawn: 0};
 const render = card => (card === null ? null : renderCard(entry.id, doc, card, replay, state));
 const left = render(entry.left);
 const right = render(entry.right);
 let cards = Number(left !== null) + Number(right !== null);
 const house = {...entry, left, right};
 if (entry.compare) {
  const cLeft = render(entry.compare.left);
  const cRight = render(entry.compare.right);
  cards += Number(cLeft !== null) + Number(cRight !== null);
  house.compare = {...entry.compare, left: cLeft, right: cRight};
 }
 return {id: entry.id, replay, cards, drawn: state.drawn, house};
}

export const sourceDir = entry => (entry.series === 'level' ? `level_${entry.split}` : entry.split);

function stripViews(house) {
 const strip = card => {
  if (card === null || card === undefined) return card;
  const {views: _views, ...rest} = card;
  return rest;
 };
 const out = {...house, left: strip(house.left), right: strip(house.right)};
 if (house.compare) {
  out.compare = {...house.compare, left: strip(house.compare.left), right: strip(house.compare.right)};
 }
 return out;
}

function checkCardViews(id, label, card, webDir) {
 if (card === null || card === undefined) return;
 assert(card.views?.wall && card.views?.sheet, `Нет views у ${id}.${label}`);
 assert(existsSync(join(webDir, card.views.wall)), card.views.wall);
 assert(existsSync(join(webDir, card.views.sheet)), card.views.sheet);
}

function validateHouses(selectedHouses, panels, webDir) {
 const seen = new Set();
 for (const sel of selectedHouses) {
  assert(!seen.has(sel.id), `Дублируется id дома: ${sel.id}`);
  seen.add(sel.id);
 }
 const byId = new Map(panels.map(p => [p.id, p]));
 assert.equal(byId.size, selectedHouses.length, 'Несовпадение числа домов');
 return selectedHouses.map(sel => {
  const panel = byId.get(sel.id);
  assert(panel, `Нет панели для ${sel.id}`);
  assert.deepEqual(stripViews(panel.house), stripViews(sel), `Панель ${sel.id} устарела или не совпадает с selected.json`);
  checkCardViews(sel.id, 'left', panel.house.left, webDir);
  checkCardViews(sel.id, 'right', panel.house.right, webDir);
  if (panel.house.compare) {
   checkCardViews(sel.id, 'compare.left', panel.house.compare.left, webDir);
   checkCardViews(sel.id, 'compare.right', panel.house.compare.right, webDir);
  }
  return panel.house;
 });
}

export function finish(options = {}) {
 const rootDir = options.rootDir ?? ROOT;
 const webDir = options.webDir ?? join(rootDir, 'gallery/');
 const assetsDir = options.assetsDir ?? ASSETS_DEFAULT;
 const selected = readJson(rootDir, 'selected.json');
 const panels = selected.houses.map(({id}) => readJson(rootDir, `panels/${id}.json`));
 const houses = validateHouses(selected.houses, panels, webDir);
 mkdirSync(webDir, {recursive: true});
 for (const name of ASSETS) copyFileSync(join(assetsDir, name), join(webDir, name));
 const payload = JSON.stringify({brief: selected.brief, houses});
 writeFileSync(join(webDir, 'gallery-data.js'), `globalThis.GF11_DATA = ${payload};\n`);
 const stats = {
  houses: panels.length,
  cards: panels.reduce((s, p) => s + p.cards, 0),
  drawn: panels.reduce((s, p) => s + p.drawn, 0),
  replayed: panels.filter(p => p.replay).length,
 };
 console.log(stats);
 return stats;
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
 const args = process.argv.slice(2);
 if (args[0] === 'finish') finish();
 else {
  const [split, part = '0', total = '1'] = args;
  assert.equal(split, 'test', 'Usage: node tools/hybrid/gf11/render.mjs <test [part] [total]|finish>');
  mkdirSync(join(WEB, 'houses'), {recursive: true});
  mkdirSync(join(ROOT, 'panels'), {recursive: true});
  const selected = readJson(ROOT, 'selected.json');
  for (const [i, entry] of selected.houses.entries()) {
   const file = `panels/${entry.id}.json`;
   if (i % +total !== +part || existsSync(join(ROOT, file))) continue;
   const doc = readJson(ROOT, `${sourceDir(entry)}/${entry.id}.json`);
   const panel = renderHouse(entry, doc, i % 10 === 0);
   saveJson(ROOT, file, panel);
   console.log(entry.id, panel.cards, panel.drawn, panel.replay);
  }
 }
}
