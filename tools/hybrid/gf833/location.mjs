import assert from 'node:assert/strict';

const CAP = 2.0;
const SHUTTER_IDS = new Set([45, 47, 48]);
const SITE_IDS = new Set([13, 17, 45, 47, 48, 54, 55]);
const SPACING_IDS = new Set([13, 17]);
const PILASTER_IDS = new Set([5, 6, 7]);
const SHIELD_ID = 183;

function validate(h, row, attempts) {
  assert(h && Array.isArray(h.walls) && h.decor && Array.isArray(h.decor.parts), 'Invalid house geometry');
  assert(row && Array.isArray(row.changes) && row.changes.length > 0, 'Row requires non-empty changes');
  assert(Array.isArray(attempts) && attempts.length <= 2, 'attempts must be array of length <= 2');
  for (const [w, i] of row.changes) {
    assert(h.walls[w]?.openings?.[i], `Opening [${w}, ${i}] not found`);
  }
}

function partBounds(part) {
  if (!Array.isArray(part.points) || !part.points.length) return null;
  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  for (const [x, y] of part.points) {
    if (x < x0) x0 = x;
    if (x > x1) x1 = x;
    if (y < y0) y0 = y;
    if (y > y1) y1 = y;
  }
  return [x0, x1, y0, y1];
}

function parseAttempts(attempts) {
  const lost = [];
  const added = [];
  let geomFails = 0;
  let lightFails = 0;
  for (const a of attempts) {
    const reason = String(a?.reason ?? '');
    const detail = a?.detail ?? {};
    if ((Array.isArray(detail.geometry) && detail.geometry.length) || reason.includes('геометрия')) geomFails += 1;
    if (reason.includes('свет') || reason.includes('тен')) lightFails += 1;
    for (const it of detail.lost ?? []) {
      lost.push({code: it.code, wall: it.wall - 1, opening: it.opening == null ? null : it.opening - 1});
    }
    for (const it of detail.added ?? []) {
      added.push({code: it.code, wall: it.wall - 1, opening: it.opening == null ? null : it.opening - 1});
    }
  }
  return {lost, added, geomFails, lightFails};
}

function computeDeltas(row, k) {
  const dw = (row.cm ?? 10) / 100;
  const rawShift = row.shifts?.[k] ?? 0;
  const du = row.adjust ? rawShift / 100 : row.cm === 5 ? 0.025 * rawShift : 0;
  const dsill = row.adjust ? (row.sills?.[k] ?? 0) / 100 : 0;
  return {dw, du, dsill, shiftCm: row.adjust ? rawShift : row.cm === 5 ? rawShift * 2.5 : 0, sillCm: row.adjust ? (row.sills?.[k] ?? 0) : 0};
}

function geometryClearances(h, row, lost, conflictWalls) {
  const wallParts = new Map();
  for (const p of h.decor.parts) {
    const box = partBounds(p);
    if (!box) continue;
    const list = wallParts.get(p.wall) ?? [];
    list.push({part: p, box});
    wallParts.set(p.wall, list);
  }
  const lostCodeByWall = new Map();
  for (const it of lost) {
    const set = lostCodeByWall.get(it.wall) ?? new Set();
    set.add(it.code);
    lostCodeByWall.set(it.wall, set);
  }

  let shiftedOnConflict = 0, silledOnConflict = 0, shiftAbsSum = 0, sillSum = 0;
  let gapDeltaMin = Infinity, movedAway = 0, otherGapMin = CAP, otherHits = 0;
  let anyConflictPart = false;

  for (let k = 0; k < row.changes.length; k++) {
    const [wIdx, oIdx] = row.changes[k];
    const o = h.walls[wIdx].openings[oIdx];
    const outer = h.metrics?.details?.[wIdx]?.items?.[oIdx]?.outer ?? o;
    const {dw, du, dsill, shiftCm, sillCm} = computeDeltas(row, k);
    shiftAbsSum += Math.abs(shiftCm);
    sillSum += sillCm;
    if (conflictWalls.has(wIdx)) {
      if (shiftCm !== 0) shiftedOnConflict += 1;
      if (sillCm > 0) silledOnConflict += 1;
    }

    const oldL = outer.u - outer.width / 2, oldR = outer.u + outer.width / 2;
    const newL = outer.u + du - (outer.width + dw) / 2, newR = outer.u + du + (outer.width + dw) / 2;
    const newB = outer.b + dsill, newT = outer.t;
    const lostCodes = lostCodeByWall.get(wIdx);

    for (const {part, box} of wallParts.get(wIdx) ?? []) {
      if (part.opening === oIdx) continue;
      const [px0, px1, py0, py1] = box;
      if (!(py0 < newT + 0.02 && py1 > newB - 0.02)) continue;
      const newGap = Math.max(px0 - newR, newL - px1);
      otherGapMin = Math.min(otherGapMin, newGap);
      if (newGap < 0.02) otherHits += 1;
      if (lostCodes?.has(part.id)) {
        anyConflictPart = true;
        const oldGap = Math.max(px0 - oldR, oldL - px1);
        const delta = newGap - oldGap;
        gapDeltaMin = Math.min(gapDeltaMin, delta);
        if (delta > 1e-4) movedAway += 1;
      }
    }
  }
  return {
    shiftedOnConflict, silledOnConflict, shiftAbsSum, sillSum,
    gapDeltaMin: anyConflictPart ? gapDeltaMin : 0,
    movedAway, otherGapMin: Math.min(CAP, otherGapMin), otherHits,
  };
}

function repairCoverage(row, lost, added) {
  const rep = row.repair ?? {};
  const loc = rep.local32 ?? null;
  const repWalls = new Set(rep.walls ?? []);
  const locWalls = new Set(loc?.walls ?? []);
  const foldSet = new Set((loc?.fold ?? []).map(a => a.join(':')));
  const locSites = new Set((loc?.sites ?? []).map(a => a.join(':')));
  const globSites = new Set((rep.sites ?? []).map(a => a.join(':')));
  const pilWalls = new Set(rep.link?.walls ?? []);

  let foldCov = 0, sitesCov = 0, railCov = 0, spacingCov = 0, pilasterCov = 0, uncovered = 0;
  for (const it of lost) {
    const key = `${it.code}:${it.wall}:${it.opening}`;
    let ok = false;
    if (SHUTTER_IDS.has(it.code) && (foldSet.has(key) || (rep.fold && (!repWalls.size || repWalls.has(it.wall))))) {
      foldCov += 1;
      ok = true;
    } else if (it.code === 55 && loc?.rail === true) {
      railCov = 1;
      ok = true;
    } else if (SPACING_IDS.has(it.code) && rep.spacing && (!repWalls.size || repWalls.has(it.wall))) {
      spacingCov += 1;
      ok = true;
    } else if (PILASTER_IDS.has(it.code) && rep.link?.pilaster && (!pilWalls.size || pilWalls.has(it.wall))) {
      pilasterCov += 1;
      ok = true;
    } else if (SHUTTER_IDS.has(it.code) && rep.boards && (!repWalls.size || repWalls.has(it.wall))) {
      ok = true;
    }
    if (!ok) uncovered += 1;
  }
  for (const it of added) {
    const key = `${it.code}:${it.wall}:${it.opening}`;
    let ok = false;
    if (it.code === 55 && loc?.rail === true) {
      railCov = 1;
      ok = true;
    } else if (SITE_IDS.has(it.code)) {
      const blockedByLoc = loc && locWalls.has(it.wall) && !locSites.has(key);
      const blockedByGlob = Array.isArray(rep.sites) && !globSites.has(key);
      if (blockedByLoc || blockedByGlob) {
        sitesCov += 1;
        ok = true;
      }
    }
    if (!ok) uncovered += 1;
  }
  return {hasLocal32: loc ? 1 : 0, foldCov, sitesCov, railCov, spacingCov, pilasterCov, uncovered};
}

export function location(h, row, attempts = []) {
  validate(h, row, attempts);
  const {lost, added, geomFails, lightFails} = parseAttempts(attempts);
  const touchedWalls = new Set(row.changes.map(([w]) => w));
  const touchedOpenings = new Set(row.changes.map(([w, i]) => `${w}:${i}`));
  const conflictWalls = new Set([...lost.map(x => x.wall), ...added.map(x => x.wall)]);

  const g = geometryClearances(h, row, lost, conflictWalls);
  const cov = repairCoverage(row, lost, added);

  const shieldAddedBefore = added.some(x => x.code === SHIELD_ID) ? 1 : 0;
  const houseHasShieldItem = (h.c?.decor?.items ?? []).includes(SHIELD_ID);
  const wallHasShield = w => h.decor.parts.some(p => p.wall === w && p.id === SHIELD_ID);
  const shieldRisk = (shieldAddedBefore || houseHasShieldItem)
    && (g.sillSum > 0 || g.shiftAbsSum > 0)
    && [...touchedWalls].some(w => !wallHasShield(w))
    ? 1 : 0;

  return {
    loc_attempts_count: attempts.length,
    loc_lost_count: lost.length,
    loc_added_count: added.length,
    loc_geom_fail_count: geomFails,
    loc_light_fail_count: lightFails,
    loc_lost_wall_hit: lost.filter(x => touchedWalls.has(x.wall)).length,
    loc_added_wall_hit: added.filter(x => touchedWalls.has(x.wall)).length,
    loc_lost_opening_hit: lost.filter(x => x.opening != null && touchedOpenings.has(`${x.wall}:${x.opening}`)).length,
    loc_shifted_on_conflict: g.shiftedOnConflict,
    loc_silled_on_conflict: g.silledOnConflict,
    loc_shift_abs_sum: g.shiftAbsSum,
    loc_sill_sum: g.sillSum,
    loc_conflict_gap_delta_min: g.gapDeltaMin,
    loc_conflict_moved_away: g.movedAway,
    loc_other_part_gap_min: g.otherGapMin,
    loc_other_part_hits: g.otherHits,
    loc_shield_added_before: shieldAddedBefore,
    loc_shield_risk: shieldRisk,
    loc_has_local32: cov.hasLocal32,
    loc_local32_fold_covered: cov.foldCov,
    loc_local32_sites_covered: cov.sitesCov,
    loc_local32_rail_covered: cov.railCov,
    loc_repair_spacing_covered: cov.spacingCov,
    loc_repair_pilaster_covered: cov.pilasterCov,
    loc_uncovered_decor_conflicts: cov.uncovered,
  };
}
