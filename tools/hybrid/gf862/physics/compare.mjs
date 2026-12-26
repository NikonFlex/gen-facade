/**
 * Independent Neon-precision verification table for Block 7 (gf#862).
 * Does NOT modify frozen raw.json, summary.json, manifest.json, or the 5 frozen modules.
 *
 * Usage:
 *   GF37_FINAL=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 node tools/hybrid/gf862/physics/compare.mjs
 */

import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { performance } from 'node:perf_hooks';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { lightGeometry } from '../../fresh/arch34/light.mjs';
import { generate } from '../../fresh/synth/core.mjs';
import { daylightStudy } from '../../fresh/synth/daylight.mjs';
import { sightPlan, sightlines } from '../../fresh/synth/sightlines.mjs';
import { lib } from '../../gf88/scan.mjs';
import {
  applyHeightDelta,
  buildLightIndex,
  createIncrementalState,
  evaluateAtHeights,
} from './index.mjs';
import { evaluatePhysicalOutcomes } from './judge.mjs';

const HERE = fileURLToPath(new URL('./', import.meta.url));
const LIGHT_USES = new Set(['living', 'kitchen', 'bedroom']);
const EPS = 1e-8;
const readJson = (p) => JSON.parse(readFileSync(p, 'utf8'));
const sha256File = (p) => createHash('sha256').update(readFileSync(p)).digest('hex');

function recommendedTrial(task) {
  if (!task?.portfolio?.length) return null;
  const slot = task.portfolio[0];
  return task.trials.find((t) => t.slot === slot) ?? null;
}

// Measures FULL Studio daylightStudy from scratch (including sightlines build + neighbours clone)
function measureStudioFullCall(scene, plan, includeNeighbours, shiftMeters, step = 0.1) {
  const t0 = performance.now();
  const neigh = structuredClone(scene.metrics.neighbours);
  if (shiftMeters !== 0) {
    for (const { box } of neigh.volumes) {
      box.size[1] += shiftMeters;
      box.center[1] += shiftMeters / 2;
    }
  }
  const lux = {};
  for (const { floor, rooms, partitions } of plan.floors) {
    const points = rooms
      .filter((r) => LIGHT_USES.has(r.use))
      .map(({ id, center: [x, y] }) => ({ id, x, y, height: 0.85 }));
    if (!points.length) continue;
    const s = {
      ...scene,
      c: { ...scene.c, sightlines: { floor, partitions, tolerance: 0.1, goal: 'observe' } },
      metrics: { ...scene.metrics, neighbours: neigh },
    };
    s.metrics.sightlines = sightlines(s, sightPlan(s));
    s.c.daylight = { floor, points, transmission: 0.7, outdoor: 10000, sky: 'overcast', step };
    for (const p of daylightStudy(s, includeNeighbours).points) lux[p.id] = p.lux;
  }
  return { lux, ms: performance.now() - t0 };
}

function auditMetrics(panel, changes, v2Root) {
  const rows = [];
  for (const house of panel.houses) {
    const { tasks } = readJson(join(v2Root, 'raw', `${house.id}.json`));
    const agentTasks = Object.fromEntries(tasks.filter((t) => t.method === 'agent').map((t) => [t.brief, t]));
    const ch = changes[house.id]?.agent;
    assert.equal(typeof ch?.physical, 'boolean', `Missing boolean changes.${house.id}.agent.physical`);
    const lightRec = recommendedTrial(agentTasks.light);
    const privRec = recommendedTrial(agentTasks.private);
    const dLight = lightRec && privRec ? Number((lightRec.light - privRec.light).toFixed(8)) : null;
    const dPriv = lightRec && privRec ? Number((lightRec.privacy - privRec.privacy).toFixed(8)) : null;
    // Exact reproduction of gf861/analysis/report.py:49-55 (NO full guard!)
    const v2ReportPyNoFull = Boolean(ch.physical && lightRec && privRec && dLight >= 10 && dPriv >= 10);
    const fixed = evaluatePhysicalOutcomes(agentTasks.light, agentTasks.private, ch.physical);
    rows.push({
      house: house.id,
      changesAgentPhysical: ch.physical,
      lightSlot: lightRec?.slot ?? null,
      lightFull: lightRec?.full ?? null,
      privateSlot: privRec?.slot ?? null,
      privateFull: privRec?.full ?? null,
      lightGain: dLight,
      privacyGain: dPriv,
      v2ReportPyNoFull,
      legacyBothShiftsWithFull: fixed.legacyPhysical,
      gf862Fulfilled: fixed.fulfilled,
      gf862Reacted: fixed.reacted,
      gf862ReactionMode: fixed.reactionMode,
      gf862SharedProject: fixed.sharedProject,
      gf862HasPairs: fixed.hasPairs,
    });
  }
  return {
    schemaConfirmed: 'changes[houseId].agent.physical (boolean)',
    counts: {
      changesAgentPhysical: rows.filter((r) => r.changesAgentPhysical).length,
      v2ReportPyNoFull: rows.filter((r) => r.v2ReportPyNoFull).length,
      legacyBothShiftsWithFull: rows.filter((r) => r.legacyBothShiftsWithFull).length,
      gf862Fulfilled: rows.filter((r) => r.gf862Fulfilled).length,
      gf862Reacted: rows.filter((r) => r.gf862Reacted).length,
      gf862SharedProject: rows.filter((r) => r.gf862SharedProject).length,
      gf862HasPairs: rows.filter((r) => r.gf862HasPairs).length,
    },
    houses: rows,
  };
}

export function runCompare(v2Root = 'outputs/gf861-v2', outPath = 'outputs/gf862/physics/compare.json') {
  const panelPath = join(v2Root, 'panel.json');
  const changesPath = join(v2Root, 'changes.json');
  const panel = readJson(panelPath);
  const changes = readJson(changesPath);
  const metricAudit = auditMetrics(panel, changes, v2Root);

  const houses = [];
  let globalMaxIdxDiff = 0;
  let globalMaxIncDiff = 0;
  let globalMaxIncVsFull = 0;
  let totalBuildMs = 0;
  let totalStudioCallMs = 0;
  let totalStudioCalls = 0;
  let totalIncMs = 0;
  let totalIncUpdates = 0;
  let totalFullScanMs = 0;
  let totalFullScans = 0;

  for (const house of panel.houses) {
    const raw = readJson(join(v2Root, 'raw', `${house.id}.json`));
    let picked = null;
    for (const task of raw.tasks.filter((t) => t.method === 'agent')) {
      const trial = task.trials.find((t) => t.eligible);
      if (trial) {
        picked = { brief: task.brief, trial };
        break;
      }
    }
    if (!picked) {
      houses.push({ house: house.id, skipped: true, reason: 'no_eligible_agent_trial' });
      continue;
    }

    const scene = lightGeometry(generate(lib, structuredClone(picked.trial.result.project.input)));
    const sBare = measureStudioFullCall(scene, house.plan, false, 0, 0.1);
    const sBase = measureStudioFullCall(scene, house.plan, true, 0, 0.1);
    const sMid = measureStudioFullCall(scene, house.plan, true, 1.5, 0.1);
    const sHigh = measureStudioFullCall(scene, house.plan, true, 3.0, 0.1);

    const tBuild = performance.now();
    const idx = buildLightIndex(scene, house.plan);
    const buildMs = performance.now() - tBuild;

    const topsBare = Object.fromEntries(idx.neighbours.map((n) => [n.id, n.bottom - 1]));
    const topsBase = Object.fromEntries(idx.neighbours.map((n) => [n.id, n.baseTop]));
    const topsMid = Object.fromEntries(idx.neighbours.map((n) => [n.id, n.baseTop + 1.5]));
    const topsHigh = Object.fromEntries(idx.neighbours.map((n) => [n.id, n.baseTop + 3.0]));

    // Indexed full scans
    const fTimes = {};
    const fLux = {};
    for (const [k, tops] of [['bare', topsBare], ['base', topsBase], ['mid', topsMid], ['high', topsHigh]]) {
      const t0 = performance.now();
      fLux[k] = evaluateAtHeights(idx, tops).lux;
      fTimes[k] = performance.now() - t0;
    }

    // Incremental updates: init at bare, then bare -> base -> mid -> high -> base
    const state = createIncrementalState(idx, topsBare);
    const incLux = { bare: { ...state.lux } };
    const incTimes = {};
    const incMeta = {};
    for (const [label, nextTops] of [['base', topsBase], ['mid', topsMid], ['high', topsHigh], ['backToBase', topsBase]]) {
      const t0 = performance.now();
      const res = applyHeightDelta(idx, state, nextTops);
      const ms = performance.now() - t0;
      incTimes[label] = ms;
      incMeta[label] = { touchedEntries: res.touchedEntries, transitions: res.transitions };
      if (label !== 'backToBase') incLux[label] = { ...state.lux };
    }

    const studioLux = { bare: sBare.lux, base: sBase.lux, mid: sMid.lux, high: sHigh.lux };
    const studioTimes = { bare: sBare.ms, base: sBase.ms, mid: sMid.ms, high: sHigh.ms };
    const rooms = {};
    let maxIdxDiff = 0;
    let maxIncDiff = 0;
    let maxIncVsFull = 0;
    for (const roomId of idx.roomIds) {
      rooms[roomId] = {};
      for (const k of ['bare', 'base', 'mid', 'high']) {
        const dIdx = Math.abs(fLux[k][roomId] - studioLux[k][roomId]);
        const dInc = Math.abs(incLux[k][roomId] - studioLux[k][roomId]);
        const dIf = Math.abs(incLux[k][roomId] - fLux[k][roomId]);
        if (dIdx > maxIdxDiff) maxIdxDiff = dIdx;
        if (dInc > maxIncDiff) maxIncDiff = dInc;
        if (dIf > maxIncVsFull) maxIncVsFull = dIf;
        assert.ok(dIdx <= EPS, `idx mismatch ${house.id}/${roomId}/${k}: ${dIdx}`);
        assert.ok(dInc <= EPS, `inc mismatch ${house.id}/${roomId}/${k}: ${dInc}`);
        rooms[roomId][k] = {
          studio: studioLux[k][roomId],
          indexFull: fLux[k][roomId],
          indexInc: incLux[k][roomId],
          diffIdx: dIdx,
          diffInc: dInc,
        };
      }
    }
    if (maxIdxDiff > globalMaxIdxDiff) globalMaxIdxDiff = maxIdxDiff;
    if (maxIncDiff > globalMaxIncDiff) globalMaxIncDiff = maxIncDiff;
    if (maxIncVsFull > globalMaxIncVsFull) globalMaxIncVsFull = maxIncVsFull;

    // Speedup & break-even vs FULL Studio daylightStudy call from scratch (base, mid, high)
    const meanStudioCallMs = (sBase.ms + sMid.ms + sHigh.ms) / 3;
    const meanIncUpdateMs = (incTimes.base + incTimes.mid + incTimes.high + incTimes.backToBase) / 4;
    const meanFullScanMs = (fTimes.base + fTimes.mid + fTimes.high) / 3;

    totalBuildMs += buildMs;
    totalStudioCallMs += sBase.ms + sMid.ms + sHigh.ms;
    totalStudioCalls += 3;
    totalIncMs += incTimes.base + incTimes.mid + incTimes.high + incTimes.backToBase;
    totalIncUpdates += 4;
    totalFullScanMs += fTimes.base + fTimes.mid + fTimes.high;
    totalFullScans += 3;

    houses.push({
      house: house.id,
      skipped: false,
      brief: picked.brief,
      slot: picked.trial.slot,
      neighboursCount: idx.neighbours.length,
      indexedRays: idx.rays.length,
      overlappingRays: idx.rays.filter((r) => r.hits.length >= 2).length,
      maxIdxDiff,
      maxIncDiff,
      maxIncVsFull,
      timingsMs: {
        indexBuildMs: buildMs,
        studio: studioTimes,
        meanStudioCallMs,
        indexFullScan: fTimes,
        meanFullScanMs,
        indexInc: incTimes,
        meanIncUpdateMs,
        speedupIncVsStudio: meanIncUpdateMs > 0 ? meanStudioCallMs / meanIncUpdateMs : null,
        breakEvenQueriesVsStudio:
          meanStudioCallMs > meanIncUpdateMs ? buildMs / (meanStudioCallMs - meanIncUpdateMs) : null,
      },
      incMeta,
      rooms,
    });
  }

  const meanStudioCallMs = totalStudioCallMs / totalStudioCalls;
  const meanIncUpdateMs = totalIncMs / totalIncUpdates;
  const meanFullScanMs = totalFullScanMs / totalFullScans;
  const tested = houses.filter((h) => !h.skipped).length;
  const meanBuildMs = totalBuildMs / tested;

  const result = {
    createdAt: new Date().toISOString(),
    scriptSha256: sha256File(join(HERE, 'compare.mjs')),
    inputs: {
      panel: sha256File(panelPath),
      changes: sha256File(changesPath),
    },
    metricAudit,
    summary: {
      housesTested: tested,
      housesSkipped: houses.length - tested,
      globalMaxIdxDiff,
      globalMaxIncDiff,
      globalMaxIncVsFull,
      meanBuildMs,
      meanStudioCallMs,
      meanFullScanMs,
      meanIncUpdateMs,
      speedupIncVsStudio: meanStudioCallMs / meanIncUpdateMs,
      speedupFullScanVsStudio: meanStudioCallMs / meanFullScanMs,
      breakEvenQueriesVsStudio: meanBuildMs / (meanStudioCallMs - meanIncUpdateMs),
      breakEvenQueriesFullScanVsStudio: meanBuildMs / (meanStudioCallMs - meanFullScanMs),
    },
    houses,
  };

  writeFileSync(outPath, JSON.stringify(result, null, 2) + '\n');
  return result;
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  const res = runCompare();
  console.log('compare done:', JSON.stringify(res.metricAudit.counts), JSON.stringify(res.summary));
}
