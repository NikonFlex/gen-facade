import {isDeepStrictEqual as same} from 'node:util';

const EPS = 1e-6;

function replaceOnce(source, target, replacement, label) {
 const first = source.indexOf(target);
 if (first === -1) {
  throw new Error(`patchFinishes: не найден фрагмент «${label}»`);
 }
 if (source.indexOf(target, first + target.length) !== -1) {
  throw new Error(`patchFinishes: фрагмент «${label}» встречается более одного раза`);
 }
 return source.slice(0, first) + replacement + source.slice(first + target.length);
}

export function patchFinishes(source) {
 if (typeof source !== 'string') {
  throw new TypeError('patchFinishes: ожидается строка исходника finishes.mjs');
 }
 let out = source;
 out = replaceOnce(
  out,
  ' const bands=[...presets(h),...c.bands];\n validate(lib,h,bands);\n const walls=h.walls.map((w,i)=>{\n  const list=bands.filter(z=>z.wall===i),zones=list.map(z=>zone(h,w,z,list));',
  ` const presetList=presets(h);
 const entryPreset=c.finish==='entry'?presetList.find(z=>z.wall===0&&z.role==='accent'&&z.material==='wood'):null;
 const entryZones=new Set();
 const bands=[...presetList,...c.bands];
 validate(lib,h,bands);
 const walls=h.walls.map((w,i)=>{
  const list=bands.filter(z=>z.wall===i),zones=list.map(z=>{const item=zone(h,w,z,list);if(z===entryPreset)entryZones.add(item);return item;});`,
  'bands and walls',
 );
 out = replaceOnce(
  out,
  ` for(const z of zones){\n  const color=p[z.role];\n  Object.assign(z,{color,roof:pair(color,p.roof),trim:pair(color,p.trim),main:pair(color,p.main)});\n }`,
  ` const gf84Color=(c.gf84Tint===8||c.gf84Tint===9)?lib.themes?.[c.gf84Tint]?.colors?.accent:undefined;
 for(const z of zones){
  const color=(gf84Color&&entryZones.has(z))?gf84Color:p[z.role];
  Object.assign(z,{color,roof:pair(color,p.roof),trim:pair(color,p.trim),main:pair(color,p.main)});
 }`,
  'zone coloring loop',
 );
 return out;
}

function zoneShape(z) {
 const copy = {...z};
 delete copy.color;
 delete copy.roof;
 delete copy.trim;
 delete copy.main;
 return copy;
}

function zoneColorChanged(a, b) {
 return (
  a.color !== b.color ||
  !same(a.main, b.main) ||
  !same(a.roof, b.roof) ||
  !same(a.trim, b.trim)
 );
}

function coversEntry(z, walls) {
 const entries = (walls ?? []).flatMap((w, idx) =>
  (w.openings ?? [])
   .filter(o => o.kind === 'entry')
   .map(o => ({wall: w.index ?? idx, u: o.u, width: o.width, b: o.b, t: o.t})),
 );
 return entries.some(
  e =>
   z.wall === e.wall &&
   z.from <= e.u - e.width / 2 + EPS &&
   z.to >= e.u + e.width / 2 - EPS &&
   z.bottom <= e.b + EPS &&
   z.top >= e.t - EPS,
 );
}

export function verifyTint(beforeH, afterH, expectedColor) {
 const fail = (reason, before = null, after = null) => ({ok: false, reason, before, after});
 if (typeof expectedColor !== 'string' || !expectedColor.trim()) {
  return fail('Не задан ожидаемый цвет вставки.');
 }
 const a = beforeH?.metrics?.finishes?.zones;
 const b = afterH?.metrics?.finishes?.zones;
 if (!Array.isArray(a) || !Array.isArray(b) || !a.length || a.length !== b.length) {
  return fail('Не совпадает число зон отделки до и после перекраски.');
 }
 if (!same(beforeH.colors, afterH.colors)) {
  return fail('Изменилась палитра h.colors.');
 }
 if (!same(beforeH.decor?.parts ?? [], afterH.decor?.parts ?? [])) {
  return fail('Изменились детали декора.');
 }
 if (!same(beforeH.walls, afterH.walls) || !same(beforeH.roofForm, afterH.roofForm)) {
  return fail('Изменилась геометрия стен или крыши.');
 }
 const changed = [];
 for (let i = 0; i < a.length; i++) {
  if (!same(zoneShape(a[i]), zoneShape(b[i]))) {
   return fail(`Изменилась структура или материал зоны ${i}.`);
  }
  if (zoneColorChanged(a[i], b[i])) {
   changed.push({beforeZone: a[i], afterZone: b[i]});
  }
 }
 if (changed.length !== 1) {
  return fail(`Ожидалась ровно одна перекрашенная зона, найдено ${changed.length}.`);
 }
 const {beforeZone, afterZone} = changed[0];
 const before = Number.isFinite(beforeZone.main?.delta) ? beforeZone.main.delta : null;
 const after = Number.isFinite(afterZone.main?.delta) ? afterZone.main.delta : null;
 if (afterZone.role !== 'accent' || afterZone.material !== 'wood' || !(Number(afterZone.exposed) > 0)) {
  return fail('Перекрашена не видимая деревянная акцентная зона.', before, after);
 }
 if (!coversEntry(afterZone, beforeH.walls)) {
  return fail('Перекрашенная зона не охватывает входную дверь.', before, after);
 }
 if (typeof afterZone.color !== 'string' || afterZone.color.toLowerCase() !== expectedColor.toLowerCase()) {
  return fail(`Цвет входной зоны ${afterZone.color} не совпадает с ожидаемым ${expectedColor}.`, before, after);
 }
 if (before === null || after === null) {
  return fail('Отсутствует OKLab delta для входной зоны.', before, after);
 }
 return {ok: true, reason: '', before, after};
}
