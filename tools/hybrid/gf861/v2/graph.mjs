import {catalogue} from '../../fresh/arch37/catalogue.mjs';
import {generate} from '../../fresh/synth/core.mjs';
import {basis} from '../../fresh/synth/decks.mjs';
import {findRoom} from '../../gf5/geometry.mjs';

const EPS = 1e-7;
const BASELINE_SETTINGS = Object.freeze({composition: 'balanced', rhythm: 'regular', order: 'observe'});
const GATE_THRESHOLDS = Object.freeze({living: 150, other: 100, rays: 47, row: 0.75, errors: 0.1});
const GATE_KEYS = ['living', 'other', 'street', 'aligned', 'rhythm', 'proportions'];
const GATE_DIRECTIONS = Object.freeze({
 living: 'Провален gate living (< 150 лк): увеличьте остекление гостиной (composition=open или split/shift).',
 other: 'Провален gate other (< 100 лк в кухне/спальне): увеличьте окна этих комнат.',
 street: 'Провален gate street (> 47 из 201 луча через стену 0): уменьшите/сдвиньте окна спальни или смените composition на quiet.',
 aligned: 'Провален gate aligned (< 75% выровненных рядов): выровняйте верх окон или смените composition/rhythm.',
 rhythm: 'Провален gate rhythm (< 75% ритмичных пролётов): выберите regular/paired или уберите асимметричный shift.',
 proportions: 'Провален gate proportions (> 10% ошибок отступов/простенков/пропорций): скорректируйте окна по сетке.',
});
const CHECK_DIRECTIONS = Object.freeze({
 livingLux: 'Увеличьте остекление гостиной: смените composition на open или примените split/shift в гостиной.',
 wide: 'Добейтесь окна в гостиной шириной ≥ 1.80 м (open/balanced или смените composition/rhythm; split сохраняет ширину окна и не сужает его).',
 privateStreet: 'Снизьте видимость спальни с улицы (rays201): сдвиньте/уберите лишнее окно спальни на уличной стене 0 или смените composition на quiet.',
 privateNeighbours: 'Уберите или сдвиньте окна спален, смотрящие прямо на соседний дом (см. neighbourConflicts).',
 simpleRoof: 'Для modern выберите плоскую или односкатную крышу (roof.type="flat" или "shed", roof.form=null).',
 modernMaterial: 'Для modern выберите материал из plaster, concrete, slats, metal, cassette, panel_grid.',
 noColumns: 'Для modern исключите пилястры и классические колонны (уберите или добавьте в forbid коды 5, 6, 7, 89).',
 pilasters: 'Для classic добавьте пилястры (код 5 в decor.items/required, без запрета).',
 cornice: 'Для classic добавьте карниз (код 11 или 109 в decor.items/required).',
 classicMaterial: 'Для classic выберите материал из plaster, stone, ashlar.',
});

const isWin = o => o.kind === 'window';
const round6 = x => Math.round(x * 1e6) / 1e6;

function orientationOf(normal) {
 if (normal[1] < -0.5) return 'street';
 if (normal[1] > 0.5) return 'garden';
 return 'side';
}

function clipFront(poly) {
 const out = [];
 for (let i = 0; i < poly.length; i++) {
  const a = poly[i];
  const b = poly[(i + 1) % poly.length];
  const inA = a[1] >= -EPS;
  const inB = b[1] >= -EPS;
  if (inA) out.push(a);
  if (inA !== inB) {
   const frac = a[1] / (a[1] - b[1]);
   out.push([a[0] + (b[0] - a[0]) * frac, 0]);
  }
 }
 return out;
}

function neighbourSpan(wallBasis, start, bounds) {
 const [x0, y0, x1, y1] = bounds;
 const corners = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]];
 const local = corners.map(([x, y]) => {
  const dx = x - start[0];
  const dy = y - start[1];
  return [
   dx * wallBasis.axis[0] + dy * wallBasis.axis[1],
   dx * wallBasis.normal[0] + dy * wallBasis.normal[1],
  ];
 });
 const clipped = clipFront(local);
 if (!clipped.length) return null;
 const us = clipped.map(p => p[0]);
 return [Math.min(...us), Math.max(...us)];
}

function projectedNeighbours(wall, neighbours, from, to) {
 const wb = basis(wall);
 const hits = [];
 for (const n of neighbours) {
  const span = neighbourSpan(wb, wall.start, n.bounds);
  if (!span) continue;
  if (Math.min(span[1], to) >= Math.max(span[0], from) - EPS) hits.push(n.id);
 }
 return hits;
}

function fallbackWalls(lib, input) {
 const raw = input.points ?? lib.plans[input.plan].points;
 const pts = raw.map(([x, y]) => [x * input.width, y * input.depth]);
 return pts.map((start, index) => {
  const end = pts[(index + 1) % pts.length];
  return {index, start, end, length: Math.hypot(end[0] - start[0], end[1] - start[1])};
 });
}

function runBaseline(lib, input) {
 const seedInput = {
  ...structuredClone(input),
  ...BASELINE_SETTINGS,
  fixed: null,
  lightGoal: null,
  roofView: null,
  daylight: null,
  viewStudy: null,
  sunStudy: null,
 };
 let hSeed;
 try {
  hSeed = generate(lib, seedInput);
 } catch (error) {
  return {hSeed: null, openings: null, baseline: {calls: 1, settings: {...BASELINE_SETTINGS}, source: 'failed', reason: error.message}};
 }
 try {
  const fixed = catalogue(hSeed);
  return {hSeed, openings: fixed, baseline: {calls: 1, settings: {...BASELINE_SETTINGS}, source: 'catalogue', reason: ''}};
 } catch (error) {
  const rawOpenings = hSeed.walls.map(w => w.openings);
  return {hSeed, openings: rawOpenings, baseline: {calls: 1, settings: {...BASELINE_SETTINGS}, source: 'raw', reason: error.message}};
 }
}

function indexBaselineWindows(openings, zones, level) {
 const map = new Map();
 if (!openings) return map;
 openings.forEach((row, wall) => {
  for (const o of row) {
   if (!isWin(o)) continue;
   let zone;
   try {
    zone = findRoom(zones, level, wall, o);
   } catch {
    continue;
   }
   const key = `${zone.id}|${zone.floor}|${wall}`;
   if (!map.has(key)) map.set(key, []);
   map.get(key).push({u: o.u, width: o.width, b: o.b, t: o.t});
  }
 });
 for (const list of map.values()) {
  list.sort((a, b) => a.u - b.u || a.b - b.b || a.width - b.width);
  list.forEach((w, ordinal) => { w.ordinal = ordinal; });
 }
 return map;
}

function buildWalls(rawWalls, neighbours) {
 return rawWalls.map(w => {
  const wb = basis(w);
  return {
   wall: w.index,
   length: round6(w.length),
   start: w.start,
   end: w.end,
   orientation: orientationOf(wb.normal),
   neighbours: projectedNeighbours(w, neighbours, 0, w.length),
  };
 });
}

function buildRooms(house, rawWalls, neighbours, windowsMap) {
 const rooms = [];
 for (const f of house.plan.floors) {
  for (const r of f.rooms) {
   const zones = house.plan.zones.filter(z => z.id === r.id && z.floor === f.floor);
   const walls = zones.map(z => {
    const w = rawWalls[z.wall];
    const orientation = orientationOf(basis(w).normal);
    const key = `${r.id}|${f.floor}|${z.wall}`;
    return {
     wall: z.wall,
     from: round6(z.from),
     to: round6(z.to),
     length: round6(z.to - z.from),
     orientation,
     neighbours: projectedNeighbours(w, neighbours, z.from, z.to),
     windows: (windowsMap.get(key) ?? []).map(({ordinal, u, width, b, t}) => ({ordinal, u, width, b, t})),
    };
   });
   rooms.push({id: r.id, floor: f.floor, type: r.use, area: round6(r.area), center: r.center, box: r.box, walls});
  }
 }
 return rooms;
}

export function graph(lib, house) {
 const input = house.project.input;
 const neighbours = input.neighbours ?? [];
 const {hSeed, openings, baseline} = runBaseline(lib, input);
 const rawWalls = hSeed ? hSeed.walls : fallbackWalls(lib, input);
 const windowsMap = indexBaselineWindows(openings, house.plan.zones, input.level);
 return {
  outline: house.outline,
  floors: input.floors,
  azimuth: input.plot?.front ?? house.project.yard?.front ?? null,
  rooms: buildRooms(house, rawWalls, neighbours, windowsMap),
  walls: buildWalls(rawWalls, neighbours),
  neighbours: structuredClone(neighbours),
  doors: structuredClone(house.doors),
  baseline,
 };
}

function mapResultWindows(result) {
 const wins = result?.windows ?? [];
 const nws = result?.neighbourWindows ?? [];
 const aligned = wins.map((w, i) => {
  const nw = nws[i];
  const matched = nw && nw.wall === w.wall && nw.room === w.room && nw.floor === w.floor ? nw : null;
  return {...w, neighbour: matched?.first ?? null, own: Boolean(matched?.own)};
 });
 const byKey = new Map();
 for (const w of aligned) {
  const key = `${w.room}|${w.floor}|${w.wall}`;
  if (!byKey.has(key)) byKey.set(key, []);
  byKey.get(key).push(w);
 }
 for (const list of byKey.values()) {
  list.sort((a, b) => a.u - b.u || a.b - b.b || a.width - b.width);
  list.forEach((w, ordinal) => { w.ordinal = ordinal; });
 }
 return aligned;
}

// В движке 201 луч с улицы всегда измеряется через входную стену 0 для каждой спальни,
// даже если спальня просматривается через смежные внутренние помещения без окна на стене 0.
function streetWallForRoom(room) {
 return room.use === 'bedroom' ? 0 : null;
}

function collectSkipped(result) {
 if (!result?.ok) return [];
 const reasons = new Map();
 for (const row of result.log ?? []) {
  if (row.status === 'skip' && !reasons.has(row.id)) reasons.set(row.id, row.reason);
 }
 return (result.skipped ?? []).map(id => ({id, reason: reasons.get(id) ?? 'Пропущено движком'}));
}

// Совпадает с judge.mjs:13: конфликт с соседом только при first.angle >= 0 и !own.
function collectConflicts(mappedWindows, roomTypes) {
 const conflicts = [];
 for (const w of mappedWindows) {
  if (!w.neighbour || w.neighbour.angle < 0 || w.own) continue;
  const type = roomTypes.get(w.room) ?? null;
  const isBedroom = type === 'bedroom';
  conflicts.push({
   room: w.room,
   type,
   floor: w.floor,
   wall: w.wall,
   ordinal: w.ordinal,
   u: w.u,
   width: w.width,
   neighbourId: w.neighbour.id,
   distance: round6(w.neighbour.distance),
   angle: round6(w.neighbour.angle),
   isBedroom,
   direction: isBedroom
    ? `Убрать или сдвинуть окно спальни ${w.room} (wall=${w.wall}, ordinal=${w.ordinal}), смотрящее на соседа ${w.neighbour.id}.`
    : `Окно ${w.room} (wall=${w.wall}, ordinal=${w.ordinal}) ориентировано на соседа ${w.neighbour.id}.`,
  });
 }
 return conflicts;
}

function gateRate(pair) {
 if (!Array.isArray(pair) || pair.length !== 2) return false;
 const [hits, total] = pair;
 return !total || hits / total >= GATE_THRESHOLDS.row;
}

function resolveGates(trial, result, roomTypes) {
 if (!result?.ok) return null;
 if (trial?.gates && GATE_KEYS.every(k => Object.hasOwn(trial.gates, k))) {
  return Object.fromEntries(GATE_KEYS.map(k => [k, Boolean(trial.gates[k])]));
 }
 const luxEntries = Object.entries(result.lux ?? {});
 const minOf = uses => {
  const vals = luxEntries.filter(([id]) => uses.includes(roomTypes.get(id))).map(([, v]) => v);
  return vals.length ? Math.min(...vals) : NaN;
 };
 const light = minOf(['living']);
 const other = minOf(['kitchen', 'bedroom']);
 const rayVals = Object.values(result.rays201 ?? {});
 const privacy = rayVals.length ? Math.max(...rayVals) : NaN;
 const q = result.quality ?? {};
 return {
  living: Number.isFinite(light) && light >= GATE_THRESHOLDS.living,
  other: Number.isFinite(other) && other >= GATE_THRESHOLDS.other,
  street: Number.isFinite(privacy) && privacy <= GATE_THRESHOLDS.rays,
  aligned: gateRate(q.aligned),
  rhythm: gateRate(q.rhythm),
  proportions: Number.isFinite(q.failRate) && q.failRate <= GATE_THRESHOLDS.errors,
 };
}

function roomFailedThresholds(roomUse, lux, rays201, ok) {
 if (!ok) return [];
 const out = [];
 if (roomUse === 'living' && lux !== null && lux < GATE_THRESHOLDS.living) out.push(`living<${GATE_THRESHOLDS.living}`);
 if ((roomUse === 'kitchen' || roomUse === 'bedroom') && lux !== null && lux < GATE_THRESHOLDS.other) {
  out.push(`${roomUse}<${GATE_THRESHOLDS.other}`);
 }
 if (roomUse === 'bedroom' && rays201 !== null && rays201 > GATE_THRESHOLDS.rays) {
  out.push(`bedroom>${GATE_THRESHOLDS.rays}/201`);
 }
 return out;
}

function collectDirections(ok, failedGates, failedChecks, diagnostics, conflicts) {
 const out = [];
 if (!ok) {
  for (const d of diagnostics) {
   if (d?.direction) out.push(d.direction);
  }
  return [...new Set(out)];
 }
 for (const key of failedGates) {
  if (GATE_DIRECTIONS[key]) out.push(GATE_DIRECTIONS[key]);
 }
 for (const key of failedChecks) {
  if (CHECK_DIRECTIONS[key]) out.push(CHECK_DIRECTIONS[key]);
 }
 for (const c of conflicts) {
  if (c.isBedroom) out.push(c.direction);
 }
 return [...new Set(out)];
}

function compactQuality(result) {
 const q = result?.quality;
 if (!result?.ok || !q) return null;
 return {failRate: q.failRate, aligned: q.aligned, rhythm: q.rhythm, mirror: q.mirror};
}

export function critique(house, trial) {
 const result = trial?.result ?? {};
 const ok = Boolean(result.ok);
 const diagnostics = result.diagnostics ?? [];
 const refusalCodes = ok ? [] : diagnostics.map(d => d.code).filter(Boolean);
 const roomTypes = new Map();
 for (const f of house.plan.floors) {
  for (const r of f.rooms) roomTypes.set(r.id, r.use);
 }
 const gates = resolveGates(trial, result, roomTypes);
 const failedGates = gates ? GATE_KEYS.filter(k => !gates[k]) : [];
 const checks = trial?.checks ?? {};
 const failedChecks = Object.entries(checks).filter(([, pass]) => !pass).map(([name]) => name);
 const failed = ok
  ? [...failedGates.map(k => `gate:${k}`), ...failedChecks]
  : [...(refusalCodes.length ? refusalCodes : ['compile']), ...failedChecks];
 const eligible = ok && Boolean(trial?.eligible);
 if (ok && !eligible && failed.length === 0) failed.push('eligible');

 const mapped = ok ? mapResultWindows(result) : [];
 const rooms = house.plan.floors.flatMap(f => f.rooms.map(r => {
  const roomWins = mapped
   .filter(w => w.room === r.id && w.floor === f.floor)
   .sort((a, b) => a.wall - b.wall || a.ordinal - b.ordinal)
   .map(({wall, ordinal, u, width, b, t, neighbour, own}) => ({
    wall, ordinal, u, width, b, t, neighbour: neighbour?.id ?? null, own,
   }));
  const lux = ok && Object.hasOwn(result.lux ?? {}, r.id) ? round6(result.lux[r.id]) : null;
  const rays201 = ok && r.use === 'bedroom' && Object.hasOwn(result.rays201 ?? {}, r.id) ? result.rays201[r.id] : null;
  return {
   id: r.id,
   floor: f.floor,
   type: r.use,
   lux,
   rays201,
   streetWall: streetWallForRoom(r),
   failed: roomFailedThresholds(r.use, lux, rays201, ok),
   windows: roomWins,
  };
 }));
 const neighbourConflicts = collectConflicts(mapped, roomTypes);
 const directions = collectDirections(ok, failedGates, failedChecks, diagnostics, neighbourConflicts);
 if (ok && !eligible && directions.length === 0) {
  directions.push('Концепт не прошёл обязательные пороги eligible (проверьте gates и паспорт комнат).');
 }
 return {
  slot: trial?.slot ?? null,
  ok,
  eligible,
  full: Boolean(trial?.full),
  score: trial?.score ?? 0,
  gates,
  failedGates,
  failedChecks,
  failed,
  reason: result.reason ?? '',
  refusalCodes,
  directions,
  rooms,
  neighbourConflicts,
  skipped: collectSkipped(result),
  quality: compactQuality(result),
 };
}
