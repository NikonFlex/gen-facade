import assert from 'node:assert/strict';

const CAP = 2.0;
const JAMB = 0.06;
const BOARD_STEP = 0.115;
const SHUTTER_IDS = new Set([45, 47, 48]);
const BOARD_IDS = new Set([47, 48]);
const SPACING_IDS = new Set([13, 17]);
const PILASTER_IDS = new Set([5, 6, 7]);
const PANEL_IDS = new Set([15, 19, 20]);
const CORNER_IDS = new Set([1, 2, 3, 4, 8, 9, 10, 11, 12, 14]);

function validate(h, row) {
  assert(h && Array.isArray(h.walls) && h.decor && Array.isArray(h.decor.parts), 'Invalid house geometry');
  assert(row && Array.isArray(row.changes) && row.changes.length > 0, 'Row requires non-empty changes');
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

function wallPartsMap(parts, wallSet) {
  const map = new Map();
  for (const p of parts) {
    if (!wallSet.has(p.wall)) continue;
    const box = partBounds(p);
    const list = map.get(p.wall) ?? [];
    list.push({part: p, box});
    map.set(p.wall, list);
  }
  return map;
}

function expandedPierMin(wall, oIdx, newL, newR, changeMap, dw) {
  let left = newL;
  let right = wall.length - newR;
  const o = wall.openings[oIdx];
  for (let j = 0; j < wall.openings.length; j++) {
    if (j === oIdx) continue;
    const other = wall.openings[j];
    if (!(other.b < o.t && o.b < other.t)) continue;
    const dOther = changeMap.has(`${wall.index}:${j}`) ? dw : 0;
    const oL = other.u - (other.width + dOther) / 2;
    const oR = other.u + (other.width + dOther) / 2;
    if (oR <= newL) left = Math.min(left, newL - oR);
    if (oL >= newR) right = Math.min(right, oL - newR);
  }
  return Math.min(left, right);
}

function openingPartRisks(h, row, partsByWall, changeMap) {
  const dw = (row.cm ?? 10) / 100;
  const foldOn = Boolean(row.repair?.fold);
  const foldWalls = new Set(row.repair?.walls ?? []);
  const overrides = h.c?.decor?.overrides ?? {};
  let partGapMin = CAP, overlapCount = 0, nearCount = 0, cornerHits = 0;
  let shutterGapMin = CAP, shutterHits = 0, foldEdgeMin = CAP, axisMisalign = 0;
  const minPierByWall = new Map();
  const wallNeedsShutterRepair = new Set();

  for (let k = 0; k < row.changes.length; k++) {
    const [wIdx, oIdx] = row.changes[k];
    const wall = h.walls[wIdx];
    const o = wall.openings[oIdx];
    const du = row.cm === 5 ? 0.025 * (row.shifts?.[k] ?? 0) : 0;
    const outer = h.metrics?.details?.[wIdx]?.items?.[oIdx]?.outer ?? o;
    const newL = outer.u + du - (outer.width + dw) / 2;
    const newR = outer.u + du + (outer.width + dw) / 2;
    const pier = expandedPierMin(wall, oIdx, newL, newR, changeMap, dw);
    minPierByWall.set(wIdx, Math.min(minPierByWall.get(wIdx) ?? Infinity, pier));

    for (let j = 0; j < wall.openings.length; j++) {
      if (j === oIdx || changeMap.has(`${wIdx}:${j}`)) continue;
      const other = wall.openings[j];
      if (other.kind === 'window' && (other.b >= o.t || o.b >= other.t) && Math.abs(other.u - o.u) < 0.05) {
        axisMisalign += 1;
        break;
      }
    }

    const wallParts = partsByWall.get(wIdx) ?? [];
    const ownShutters = wallParts.filter(x => x.part.opening === oIdx && SHUTTER_IDS.has(x.part.id));
    const isFolded = foldOn && (!foldWalls.size || foldWalls.has(wIdx));
    const leaf = (o.width + dw) / (isFolded ? 4 : 2);
    const sL0 = o.u + du - (o.width + dw) / 2 - JAMB - leaf;
    const sL1 = o.u + du - (o.width + dw) / 2 - JAMB;
    const sR0 = o.u + du + (o.width + dw) / 2 + JAMB;
    const sR1 = o.u + du + (o.width + dw) / 2 + JAMB + leaf;
    if (ownShutters.length) {
      const edge = Math.min(sL0, wall.length - sR1);
      foldEdgeMin = Math.min(foldEdgeMin, edge);
      if (edge < 0.08) wallNeedsShutterRepair.add(wIdx);
      for (const {part} of ownShutters) {
        if (!BOARD_IDS.has(part.id)) continue;
        const sc = overrides[part.id]?.scale ?? 1;
        const n0 = Math.max(3, Math.round((o.width / 2) / (BOARD_STEP * sc)));
        const n1 = Math.max(3, Math.round(((o.width + dw) / 2) / (BOARD_STEP * sc)));
        if (n1 !== n0) wallNeedsShutterRepair.add(wIdx);
      }
    }

    for (const {part, box} of wallParts) {
      if (!box || part.opening === oIdx) continue;
      const [px0, px1, py0, py1] = box;
      if (!(py0 < outer.t + 0.02 && py1 > outer.b - 0.02)) continue;
      const hGap = Math.max(px0 - newR, newL - px1);
      partGapMin = Math.min(partGapMin, hGap);
      if (hGap < 0.02) {
        overlapCount += 1;
        if (CORNER_IDS.has(part.id)) cornerHits += 1;
      } else if (hGap < 0.15) {
        nearCount += 1;
      }
      if (ownShutters.length && py0 < o.t + 0.02 && py1 > o.b - 0.02) {
        const gL = Math.max(px0 - sL1, sL0 - px1);
        const gR = Math.max(px0 - sR1, sR0 - px1);
        const sGap = Math.min(gL, gR);
        shutterGapMin = Math.min(shutterGapMin, sGap);
        if (sGap < 0.02) {
          shutterHits += 1;
          wallNeedsShutterRepair.add(wIdx);
        }
      }
    }
  }
  return {
    partGapMin, overlapCount, nearCount, cornerHits,
    shutterGapMin, shutterHits, foldEdgeMin, axisMisalign,
    minPierByWall, wallNeedsShutterRepair,
  };
}

export function conflictFeatures(h, row) {
  validate(h, row);
  const wallSet = new Set(row.changes.map(([w]) => w));
  const changeMap = new Map(row.changes.map(([w, i], k) => [`${w}:${i}`, k]));
  const partsByWall = wallPartsMap(h.decor.parts, wallSet);
  const r = openingPartRisks(h, row, partsByWall, changeMap);

  const rep = row.repair;
  const repWalls = new Set(rep?.walls ?? []);
  const hasSites = Array.isArray(rep?.sites);
  const linkPilaster = Boolean(rep?.link?.pilaster);
  const linkWalls = new Set(rep?.link?.walls ?? []);
  const houseHasSh = h.decor.parts.some(p => SHUTTER_IDS.has(p.id));
  const houseHas1317 = h.decor.parts.some(p => SPACING_IDS.has(p.id));

  let pilasterDrop = 0, panelDrop = 0, spacingDrop = 0;
  let unrepaired1317 = 0, unrepairedShutter = 0, newSiteExposure = 0;

  for (const wIdx of wallSet) {
    const wallParts = partsByWall.get(wIdx) ?? [];
    const ids = new Set(wallParts.map(x => x.part.id));
    const minPier = r.minPierByWall.get(wIdx) ?? CAP;
    const pilThresh = linkPilaster && (!linkWalls.size || linkWalls.has(wIdx)) ? 0.46 : 0.55;
    if ([...PILASTER_IDS].some(id => ids.has(id)) && minPier < pilThresh) pilasterDrop += 1;
    if ([...PANEL_IDS].some(id => ids.has(id)) && minPier < 0.85) panelDrop += 1;
    const has1317 = ids.has(13) || ids.has(17);
    const spacingCov = Boolean(rep?.spacing) && (!repWalls.size || repWalls.has(wIdx));
    if (has1317 && !spacingCov) unrepaired1317 += 1;
    if (has1317 && (minPier < 0.36 || !spacingCov)) spacingDrop += 1;
    const shCov = Boolean(rep?.boards || rep?.fold) && (!repWalls.size || repWalls.has(wIdx));
    if (r.wallNeedsShutterRepair.has(wIdx) && !shCov) unrepairedShutter += 1;
    if (!hasSites && ((houseHas1317 && !has1317) || (houseHasSh && ![...SHUTTER_IDS].some(id => ids.has(id))))) {
      newSiteExposure += 1;
    }
  }

  return {
    risk_part_gap_min: Math.min(CAP, r.partGapMin),
    risk_part_overlap_count: r.overlapCount,
    risk_part_near_count: r.nearCount,
    risk_axis_misalign_count: r.axisMisalign,
    risk_shutter_part_gap_min: Math.min(CAP, r.shutterGapMin),
    risk_shutter_part_hits: r.shutterHits,
    risk_fold_edge_gap_min: Math.min(CAP, r.foldEdgeMin),
    risk_pilaster_drop: pilasterDrop,
    risk_panel_drop: panelDrop,
    risk_spacing_drop: spacingDrop,
    risk_corner_part_hits: r.cornerHits,
    risk_has_sites: hasSites ? 1 : 0,
    risk_sites_count: hasSites ? rep.sites.length : 0,
    risk_new_site_exposure: newSiteExposure,
    risk_unrepaired_13_17: unrepaired1317,
    risk_unrepaired_shutter: unrepairedShutter,
    risk_link_pilaster: linkPilaster ? 1 : 0,
  };
}
