/**
 * Reproducible Block 7 runner (gf#862).
 * DO NOT invoke on outputs/gf861-v2 until protocol is frozen and commanded.
 *
 * Usage:
 *   GF37_FINAL=1 OMP_NUM_THREADS=1 node tools/hybrid/gf862/physics/run.mjs
 */

import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { performance } from 'node:perf_hooks';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { lightGeometry } from '../../fresh/arch34/light.mjs';
import { generate } from '../../fresh/synth/core.mjs';
import { daylightStudy } from '../../fresh/synth/daylight.mjs';
import { sightPlan, sightlines } from '../../fresh/synth/sightlines.mjs';
import { evaluate } from '../../gf861/judge.mjs';
import { lib } from '../../gf88/scan.mjs';
import {
  applyHeightDelta,
  buildLightIndex,
  classifyIntervals,
  createIncrementalState,
  evaluateAtHeights,
  rankQueryNeighbours,
} from './index.mjs';
import { evaluatePhysicalOutcomes, THRESHOLDS } from './judge.mjs';
import { measureBedroomStreetRays } from './rays.mjs';
import { renderHeightCurveSvg, renderOverlapDiagramSvg, renderRayDensitySvg } from './svg.mjs';

const HERE = fileURLToPath(new URL('./', import.meta.url));
const CODE_FILES = ['judge.mjs', 'rays.mjs', 'index.mjs', 'svg.mjs', 'run.mjs'];
const DEFAULT_V2_ROOT = 'outputs/gf861-v2';
const DEFAULT_OUT = 'outputs/gf862/physics';
const EPS = 1e-8;

const readJson = (p) => JSON.parse(readFileSync(p, 'utf8'));
const sha256File = (p) => createHash('sha256').update(readFileSync(p)).digest('hex');

export function buildManifest(v2Root) {
  const code = Object.fromEntries(CODE_FILES.map((name) => [name, sha256File(join(HERE, name))]));
  const panelPath = join(v2Root, 'panel.json');
  const changesPath = join(v2Root, 'changes.json');
  const rawHashes = {};
  const panel = readJson(panelPath);
  for (const h of panel.houses) {
    rawHashes[h.id] = sha256File(join(v2Root, 'raw', `${h.id}.json`));
  }
  return {
    createdAt: new Date().toISOString(),
    code,
    inputs: {
      panel: sha256File(panelPath),
      changes: sha256File(changesPath),
      raw: rawHashes,
    },
  };
}

function measureStudioLux(scene, plan, includeNeighbours, shiftMeters, step) {
  const neigh = structuredClone(scene.metrics.neighbours);
  if (shiftMeters !== 0) {
    for (const { box } of neigh.volumes) {
      box.size[1] += shiftMeters;
      box.center[1] += shiftMeters / 2;
    }
  }
  const out = {};
  for (const { floor, rooms, partitions } of plan.floors) {
    const points = rooms
      .filter((r) => ['living', 'kitchen', 'bedroom'].includes(r.use))
      .map(({ id, center: [x, y] }) => ({ id, x, y, height: 0.85 }));
    if (!points.length) continue;
    const s = {
      ...scene,
      c: { ...scene.c, sightlines: { floor, partitions, tolerance: 0.1, goal: 'observe' } },
      metrics: { ...scene.metrics, neighbours: neigh },
    };
    s.metrics.sightlines = sightlines(s, sightPlan(s));
    s.c.daylight = { floor, points, transmission: 0.7, outdoor: 10000, sky: 'overcast', step };
    for (const p of daylightStudy(s, includeNeighbours).points) out[p.id] = p.lux;
  }
  return out;
}

function benchmarkIndex(idx, baseTops, highTops) {
  const t0 = performance.now();
  const state = createIncrementalState(idx, baseTops);
  const initMs = performance.now() - t0;

  let incTotal = 0;
  let fullTotal = 0;
  let touchedTotal = 0;
  let transitionTotal = 0;
  let maxIncDiff = 0;
  let incErrors = 0;
  for (const n of idx.neighbours) {
    const next = highTops[n.id];
    const s1 = performance.now();
    const res = applyHeightDelta(idx, state, { [n.id]: next });
    incTotal += performance.now() - s1;
    touchedTotal += res.touchedEntries;
    transitionTotal += res.transitions;

    const s2 = performance.now();
    const full = evaluateAtHeights(idx, state.currentTops);
    fullTotal += performance.now() - s2;
    for (const id of idx.roomIds) {
      const diff = Math.abs(state.lux[id] - full.lux[id]);
      if (diff > maxIncDiff) maxIncDiff = diff;
      if (diff > EPS) incErrors += 1;
    }
  }
  return {
    initMs,
    incTotalMs: incTotal,
    fullTotalMs: fullTotal,
    touchedTotal,
    transitionTotal,
    maxIncDiff,
    incErrors,
  };
}

function recommendedMeta(task) {
  const slot = task?.portfolio?.length ? task.portfolio[0] : null;
  const rec = slot === null ? null : (task.trials.find((t) => t.slot === slot) ?? null);
  return {
    slot,
    full: rec ? rec.full === true : false,
    light: rec ? rec.light : null,
    other: rec ? rec.other : null,
    privacy: rec ? rec.privacy : null,
    portfolioSize: task?.portfolio?.length ?? 0,
  };
}

function countStatuses(rows, key) {
  const out = { PASS: 0, FAIL: 0, QUERY: 0 };
  for (const row of rows) out[row.intervals[key].status] += 1;
  return out;
}

export function runAll(v2Root = DEFAULT_V2_ROOT, outDir = DEFAULT_OUT) {
  mkdirSync(join(outDir, 'svg'), { recursive: true });
  const manifest = buildManifest(v2Root);
  writeFileSync(join(outDir, 'manifest.json'), JSON.stringify(manifest, null, 2) + '\n');

  const panel = readJson(join(v2Root, 'panel.json'));
  const changes = readJson(join(v2Root, 'changes.json'));
  const slotRows = [];
  const houseOutcomes = [];
  const sampleOverlapRays = [];
  let overlappingRaysTotal = 0;
  let indexedRaysTotal = 0;
  let maxStudioIndexDiff = 0;
  let maxBaseRawDiff = 0;
  let maxFineVsBaseDiff = 0;
  let maxIncVsFullDiff = 0;
  let incErrorsTotal = 0;
  let monotoneViolations = 0;
  let totalBuildMs = 0;
  let totalIncMs = 0;
  let totalFullMs = 0;
  let totalTouchedEntries = 0;
  let totalTransitions = 0;
  let maxRay201Vs801Diff = 0;
  let rayGateFlips47 = 0;
  let rayBriefFlips20 = 0;
  let roomsWithRays = 0;

  for (const house of panel.houses) {
    const { tasks } = readJson(join(v2Root, 'raw', `${house.id}.json`));
    const agentTasks = Object.fromEntries(tasks.filter((t) => t.method === 'agent').map((t) => [t.brief, t]));
    houseOutcomes.push({
      id: house.id,
      ...evaluatePhysicalOutcomes(agentTasks.light, agentTasks.private, changes[house.id]?.agent?.physical),
      lightRec: recommendedMeta(agentTasks.light),
      privateRec: recommendedMeta(agentTasks.private),
    });

    for (const task of tasks.filter((t) => t.method === 'agent')) {
      for (const trial of task.trials.filter((t) => t.eligible)) {
        const r = trial.result;
        const scene = lightGeometry(generate(lib, structuredClone(r.project.input)));
        const luxBare = measureStudioLux(scene, house.plan, false, 0, 0.1);
        const luxBase = measureStudioLux(scene, house.plan, true, 0, 0.1);
        const luxMid = measureStudioLux(scene, house.plan, true, 1.5, 0.1);
        const luxHigh = measureStudioLux(scene, house.plan, true, 3.0, 0.1);
        const luxFine = measureStudioLux(scene, house.plan, true, 0, 0.05);

        for (const id of Object.keys(r.lux)) {
          const baseDiff = Math.abs(luxBase[id] - r.lux[id]);
          if (baseDiff > maxBaseRawDiff) maxBaseRawDiff = baseDiff;
          assert.ok(baseDiff <= EPS, `base mismatch ${house.id}/${trial.slot}/${id}: ${baseDiff}`);
          const fineDiff = Math.abs(luxFine[id] - luxBase[id]);
          if (fineDiff > maxFineVsBaseDiff) maxFineVsBaseDiff = fineDiff;
          if (!(luxBare[id] + EPS >= luxBase[id] && luxBase[id] + EPS >= luxMid[id] && luxMid[id] + EPS >= luxHigh[id])) {
            monotoneViolations += 1;
          }
        }

        const tBuild = performance.now();
        const idx = buildLightIndex(scene, house.plan);
        const buildMs = performance.now() - tBuild;
        totalBuildMs += buildMs;
        indexedRaysTotal += idx.rays.length;

        const baseTops = Object.fromEntries(idx.neighbours.map((n) => [n.id, n.baseTop]));
        const midTops = Object.fromEntries(idx.neighbours.map((n) => [n.id, n.baseTop + 1.5]));
        const highTops = Object.fromEntries(idx.neighbours.map((n) => [n.id, n.baseTop + 3.0]));
        const bareTops = Object.fromEntries(idx.neighbours.map((n) => [n.id, n.bottom - 1]));

        for (const [label, tops, ref] of [['bare', bareTops, luxBare], ['base', baseTops, luxBase], ['mid', midTops, luxMid], ['high', highTops, luxHigh]]) {
          const got = evaluateAtHeights(idx, tops).lux;
          for (const id of Object.keys(ref)) {
            const diff = Math.abs(got[id] - ref[id]);
            if (diff > maxStudioIndexDiff) maxStudioIndexDiff = diff;
            assert.ok(diff <= EPS, `index mismatch ${label} ${house.id}/${trial.slot}/${id}: ${diff}`);
          }
        }

        const bench = benchmarkIndex(idx, baseTops, highTops);
        totalIncMs += bench.incTotalMs;
        totalFullMs += bench.fullTotalMs;
        totalTouchedEntries += bench.touchedTotal;
        totalTransitions += bench.transitionTotal;
        if (bench.maxIncDiff > maxIncVsFullDiff) maxIncVsFullDiff = bench.maxIncDiff;
        incErrorsTotal += bench.incErrors;
        assert.equal(bench.incErrors, 0, `incremental mismatch ${house.id}/${trial.slot}`);

        const overlappingList = idx.rays.filter((ray) => ray.hits.length >= 2);
        const overlapping = overlappingList.length;
        overlappingRaysTotal += overlapping;
        if (sampleOverlapRays.length < 8 && overlappingList.length > 0) {
          const heaviest = [...overlappingList].sort((a, b) => b.weight - a.weight)[0];
          sampleOverlapRays.push({
            rayId: `${house.id}/${task.brief}#${trial.slot}:${heaviest.rayId}`,
            blockers: heaviest.hits.map((hit) => hit.neighbourId),
            weight: heaviest.weight,
          });
        }

        const rays201 = {};
        const rays801 = {};
        for (const level of house.plan.floors) {
          Object.assign(rays201, measureBedroomStreetRays(scene, level, 201, 201));
          Object.assign(rays801, measureBedroomStreetRays(scene, level, 801, 201));
        }
        for (const roomId of Object.keys(rays201)) {
          roomsWithRays += 1;
          const d = Math.abs(rays201[roomId].clear - rays801[roomId].scaled201);
          if (d > maxRay201Vs801Diff) maxRay201Vs801Diff = d;
          if ((rays201[roomId].clear <= THRESHOLDS.streetGate) !== (rays801[roomId].scaled201 <= THRESHOLDS.streetGate)) {
            rayGateFlips47 += 1;
          }
          if ((rays201[roomId].clear <= THRESHOLDS.privateBrief) !== (rays801[roomId].scaled201 <= THRESHOLDS.privateBrief)) {
            rayBriefFlips20 += 1;
          }
        }

        const intervals = classifyIntervals(idx, baseTops, highTops, THRESHOLDS);
        const queryRank = rankQueryNeighbours(idx, baseTops, highTops, THRESHOLDS.livingBrief);
        const evalByScenario = {};
        for (const [name, vals] of [['bare', luxBare], ['base', luxBase], ['mid', luxMid], ['high', luxHigh], ['fine', luxFine]]) {
          evalByScenario[name] = evaluate(house, task.brief, { ...r, lux: vals });
        }

        slotRows.push({
          house: house.id,
          brief: task.brief,
          slot: trial.slot,
          recommended: task.portfolio[0] === trial.slot,
          inPortfolio: task.portfolio.includes(trial.slot),
          indexedRays: idx.rays.length,
          overlappingRays: overlapping,
          neighboursCount: idx.neighbours.length,
          buildMs,
          bench,
          evalByScenario,
          intervals: intervals.thresholds,
          topQueryNeighbour: queryRank[0] ?? null,
          rays201,
          rays801,
        });
      }
    }
  }

  const thresholdCounts = {
    livingMin: countStatuses(slotRows, 'livingMin'),
    otherMin: countStatuses(slotRows, 'otherMin'),
    livingBrief: countStatuses(slotRows, 'livingBrief'),
  };
  const summary = {
    slots: slotRows.length,
    housesTotal: houseOutcomes.length,
    maxBaseRawDiff,
    maxStudioIndexDiff,
    maxIncVsFullDiff,
    incErrorsTotal,
    monotoneViolations,
    maxFineVsBaseDiff,
    indexedRaysTotal,
    overlappingRaysTotal,
    raysComparison: {
      roomsWithRays,
      maxRay201Vs801Diff,
      rayGateFlips47,
      rayBriefFlips20,
    },
    thresholdCounts,
    benchmark: {
      totalBuildMs,
      totalIncMs,
      totalFullMs,
      totalTouchedEntries,
      totalTransitions,
      speedupIncVsFull: totalIncMs > 0 ? totalFullMs / totalIncMs : null,
      breakEvenQueries: totalFullMs > totalIncMs ? totalBuildMs / (totalFullMs - totalIncMs) : null,
    },
    houses: houseOutcomes,
    counts: {
      fulfilled: houseOutcomes.filter((x) => x.fulfilled).length,
      reacted: houseOutcomes.filter((x) => x.reacted).length,
      sharedProject: houseOutcomes.filter((x) => x.sharedProject).length,
      hasPairs: houseOutcomes.filter((x) => x.hasPairs).length,
      legacyPhysical: houseOutcomes.filter((x) => x.legacyPhysical).length,
      emptyLightRec: houseOutcomes.filter((x) => x.lightRec.slot === null).length,
      emptyPrivateRec: houseOutcomes.filter((x) => x.privateRec.slot === null).length,
    },
  };

  writeFileSync(join(outDir, 'raw.json'), JSON.stringify({ manifest, slotRows, houseOutcomes }, null, 2) + '\n');
  writeFileSync(join(outDir, 'summary.json'), JSON.stringify(summary, null, 2) + '\n');

  const q04Rec = slotRows.find((row) => row.house === 'q04' && row.brief === 'light' && row.recommended);
  if (q04Rec) {
    writeFileSync(
      join(outDir, 'svg/q04-height-curve.svg'),
      renderHeightCurveSvg({
        title: 'q04 · свет гостиной при росте соседей',
        points: [
          { label: 'bare', lux: q04Rec.evalByScenario.bare.light },
          { label: 'base', lux: q04Rec.evalByScenario.base.light },
          { label: '+1.5m', lux: q04Rec.evalByScenario.mid.light },
          { label: '+3.0m', lux: q04Rec.evalByScenario.high.light },
        ],
        thresholds: [THRESHOLDS.livingMin, THRESHOLDS.livingBrief],
      }),
    );
  }
  const rayPairs = slotRows
    .filter((row) => row.recommended && Object.keys(row.rays201).length > 0)
    .slice(0, 12)
    .map((row) => {
      const worst201 = Math.max(...Object.values(row.rays201).map((x) => x.clear));
      const worst801 = Math.max(...Object.values(row.rays801).map((x) => x.scaled201));
      return { id: `${row.house}/${row.brief}`, rays201: worst201, scaled801: worst801 };
    });
  writeFileSync(join(outDir, 'svg/rays-201-vs-801.svg'), renderRayDensitySvg({ title: '201 vs 801 луч (норм. к 201)', pairs: rayPairs }));
  writeFileSync(
    join(outDir, 'svg/overlap-example.svg'),
    renderOverlapDiagramSvg({
      title: `Перекрывающиеся лучи (всего ${overlappingRaysTotal})`,
      rays: sampleOverlapRays,
    }),
  );
  return summary;
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  const summary = runAll();
  console.log('gf862 physics done:', JSON.stringify(summary.counts), 'maxDiff=', summary.maxStudioIndexDiff);
}
