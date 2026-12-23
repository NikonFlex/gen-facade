import assert from 'node:assert/strict';

const DELTA = 0.1;
const BOARD_STEP = 0.115;
const SHUTTER_JAMB = 0.06;
const SPACING_IDS = new Set([13, 17]);
const SHUTTER_IDS = new Set([45, 47, 48]);
const BOARD_IDS = new Set([47, 48]);
const DRAIN_IDS = new Set([116, 117, 118, 119]);

function validate(h, variant) {
  assert(h && Array.isArray(h.walls) && h.decor && Array.isArray(h.decor.parts), 'Invalid house geometry');
  assert(variant && Array.isArray(variant.changes) && variant.changes.length > 0, 'Variant requires non-empty changes');
  assert(Number.isFinite(variant.extra) && variant.extra >= 0, 'Variant extra must be non-negative');
  for (const pair of variant.changes) {
    assert(Array.isArray(pair) && pair.length === 2, 'Invalid change tuple');
    const [w, i] = pair;
    assert(h.walls[w]?.openings?.[i], `Opening [${w}, ${i}] not found`);
  }
}

function shutterLookup(h) {
  const byOpening = new Map();
  for (const p of h.decor.parts) {
    if (!SHUTTER_IDS.has(p.id) || !Number.isInteger(p.wall) || !Number.isInteger(p.opening)) continue;
    const key = `${p.wall}:${p.opening}`;
    const set = byOpening.get(key) ?? new Set();
    set.add(p.id);
    byOpening.set(key, set);
  }
  return byOpening;
}

function countSymmetryPairs(wall) {
  const wins = wall.openings.filter(o => o.kind === 'window');
  let pairs = 0;
  for (let i = 0; i < wins.length; i++) {
    for (let j = i + 1; j < wins.length; j++) {
      const a = wins[i];
      const b = wins[j];
      const sameBand = a.b < b.t && b.b < a.t;
      if (sameBand && Math.abs(a.u + b.u - wall.length) < 0.15 && Math.abs(a.width - b.width) < 0.05) {
        pairs += 1;
      }
    }
  }
  return pairs;
}

function windowMetrics(h, changes, changeSet, shutters) {
  let wMin = Infinity, wMax = -Infinity, wSum = 0, hSum = 0;
  let minEdge = Infinity, minPier = Infinity, tightCount = 0;
  let shutterWins = 0, boardJumps = 0, shutterSpaceMin = Infinity, foldRisk = 0;
  const overrides = h.c?.decor?.overrides ?? {};

  for (const [wIdx, oIdx] of changes) {
    const wall = h.walls[wIdx];
    const o = wall.openings[oIdx];
    const newW = o.width + DELTA;
    wMin = Math.min(wMin, o.width);
    wMax = Math.max(wMax, o.width);
    wSum += o.width;
    hSum += o.t - o.b;

    const edge = Math.min(o.u - newW / 2, wall.length - (o.u + newW / 2));
    minEdge = Math.min(minEdge, edge);

    let pier = wall.length;
    let shutterPier = wall.length;
    const ids = shutters.get(`${wIdx}:${oIdx}`);
    for (let j = 0; j < wall.openings.length; j++) {
      if (j === oIdx) continue;
      const other = wall.openings[j];
      if (!(other.b < o.t && o.b < other.t)) continue;
      const otherW = changeSet.has(`${wIdx}:${j}`) ? other.width + DELTA : other.width;
      const gap = Math.abs(o.u - other.u) - newW / 2 - otherW / 2;
      pier = Math.min(pier, gap);
      const otherLeaf = shutters.has(`${wIdx}:${j}`) ? otherW / 2 + SHUTTER_JAMB : 0;
      shutterPier = Math.min(shutterPier, gap - otherLeaf);
    }
    minPier = Math.min(minPier, pier);
    if (Math.min(edge, pier) < 0.35) tightCount += 1;

    if (ids) {
      shutterWins += 1;
      const leaf = newW / 2 + SHUTTER_JAMB;
      const space = Math.min(edge, shutterPier) - leaf;
      shutterSpaceMin = Math.min(shutterSpaceMin, space);
      if (space < 0.08) foldRisk += 1;
      for (const id of ids) {
        if (!BOARD_IDS.has(id)) continue;
        const s = overrides[id]?.scale ?? 1;
        const nOld = Math.max(3, Math.round((o.width / 2) / (BOARD_STEP * s)));
        const nNew = Math.max(3, Math.round((newW / 2) / (BOARD_STEP * s)));
        if (nNew !== nOld) {
          boardJumps += 1;
          break;
        }
      }
    }
  }
  return {
    win_width_min: wMin,
    win_width_mean: wSum / changes.length,
    win_width_max: wMax,
    win_height_mean: hSum / changes.length,
    min_edge_gap: minEdge,
    min_pier_gap: minPier,
    tight_gap_count: tightCount,
    shutter_space_min: shutterWins > 0 ? shutterSpaceMin : 1,
    fold_risk_count: foldRisk,
    changed_shutter_wins: shutterWins,
    board_jump_count: boardJumps,
  };
}

function decorMetrics(h, wallSet) {
  let parts1317 = 0, shutterParts = 0, drainParts = 0, otherParts = 0;
  const walls1317 = new Set();
  for (const p of h.decor.parts) {
    if (!wallSet.has(p.wall)) continue;
    if (SPACING_IDS.has(p.id)) {
      parts1317 += 1;
      walls1317.add(p.wall);
    } else if (SHUTTER_IDS.has(p.id)) {
      shutterParts += 1;
    } else if (DRAIN_IDS.has(p.id)) {
      drainParts += 1;
    } else {
      otherParts += 1;
    }
  }
  return {
    decor_13_17_parts: parts1317,
    decor_13_17_walls: walls1317.size,
    decor_shutter_parts: shutterParts,
    decor_drain_parts: drainParts,
    decor_other_parts: otherParts,
  };
}

export function features(h, variant) {
  validate(h, variant);
  const {changes, extra, repair} = variant;
  const wallSet = new Set(changes.map(([w]) => w));
  const changeSet = new Set(changes.map(([w, i]) => `${w}:${i}`));
  const shutters = shutterLookup(h);

  let wallLenMin = Infinity, openingsTotal = 0, symPairs = 0;
  for (const wIdx of wallSet) {
    const wall = h.walls[wIdx];
    wallLenMin = Math.min(wallLenMin, wall.length);
    openingsTotal += wall.openings.length;
    symPairs += countSymmetryPairs(wall);
  }

  return {
    change_count: changes.length,
    extra: Number(extra),
    affected_walls: wallSet.size,
    repair_on: repair ? 1 : 0,
    repair_spacing: repair?.spacing ? 1 : 0,
    repair_boards: repair?.boards ? 1 : 0,
    repair_fold: repair?.fold ? 1 : 0,
    repair_walls: Array.isArray(repair?.walls) ? repair.walls.length : 0,
    wall_length_min: wallLenMin,
    wall_openings_total: openingsTotal,
    floors: Number(h.c?.floors ?? 1),
    symmetry_pairs: symPairs,
    ...windowMetrics(h, changes, changeSet, shutters),
    ...decorMetrics(h, wallSet),
  };
}

export function ruleScore(h, variant) {
  const f = features(h, variant);
  const wantSpacing = f.decor_13_17_parts > 0;
  const wantBoards = f.board_jump_count > 0;
  const wantFold = f.fold_risk_count > 0;
  const wantAny = wantSpacing || wantBoards || wantFold;

  let score = -100 * f.extra;
  score += wantSpacing ? (f.repair_spacing ? 20 : -20) : (f.repair_spacing ? -12 : 0);
  score += wantBoards ? (f.repair_boards || f.repair_fold ? 20 : -20) : (f.repair_boards ? -12 : 0);
  score += wantFold ? (f.repair_fold ? 20 : -20) : (f.repair_fold ? -12 : 0);
  if (!wantAny && f.repair_on === 0) score += 5;
  if (wantAny && f.repair_on === 0) score -= 5;
  score += 0.1 * Math.min(f.min_edge_gap, f.min_pier_gap) - 0.5 * f.tight_gap_count;
  return score;
}
