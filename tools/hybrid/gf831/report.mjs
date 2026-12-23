import { panel, prior, measure, oldDoc, read, save, root, projectFor, menu, enrich } from './base.mjs';
import assert from 'node:assert/strict';
import { existsSync, mkdirSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const { render } = await import('../gf823/render.mjs');
const { findRoom } = await import('../gf5/geometry.mjs');
const { describe } = await import('../gf827/gallery.mjs');
const { collectDetails } = await import('../gf827/details.mjs');
const { side } = await import('../gf829/report.mjs');

const EPS = 1e-6;
const SUMMARY_METHODS = ['old', 'old4', 'rule', 'net', 'best'];

function sumShiftSill(row) {
  const shifts = Array.isArray(row?.shifts) ? row.shifts : [];
  const sills = Array.isArray(row?.sills) ? row.sills : [];
  let total = 0;
  for (const x of shifts) total += Math.abs(x || 0);
  for (const x of sills) total += Math.abs(x || 0);
  return total;
}

function hasNonZero(arr) {
  return Array.isArray(arr) && arr.some((x) => Math.abs(x || 0) > 0);
}

export function pickBest(oldRows, newRows) {
  const combined = [
    ...(oldRows || []).map((row, idx) => ({ source: 'old', idx, row })),
    ...(newRows || []).map((row, idx) => ({ source: 'new', idx, row })),
  ];
  let best = null;
  for (const cand of combined) {
    const r = cand.row;
    if (!r || r.ok !== true) continue;
    if (!best) {
      best = cand;
      continue;
    }
    const b = best.row;
    if (r.a > b.a + EPS) {
      best = cand;
    } else if (Math.abs(r.a - b.a) <= EPS) {
      if (r.extra < b.extra) {
        best = cand;
      } else if (r.extra === b.extra && sumShiftSill(r) < sumShiftSill(b)) {
        best = cand;
      }
    }
  }
  return best;
}

function pickFromOrder(rows, orderList, budget = 2) {
  const tried = [];
  let winIdx = -1;
  for (const idx of (orderList || []).slice(0, budget)) {
    if (!Number.isInteger(idx) || idx < 0 || idx >= rows.length) continue;
    tried.push(idx);
    if (rows[idx]?.ok === true) {
      winIdx = idx;
      break;
    }
  }
  return { tried, winIdx };
}

function formatChanges(project, row, findRoomFn) {
  if (!row || !row.ok || !Array.isArray(row.changes)) return [];
  const inp = project?.input;
  assert(inp && Array.isArray(inp.fixed) && Array.isArray(inp.rooms), 'Нет input.fixed или input.rooms для findRoom');
  const changes = row.changes.map(([w, i], k) => {
    const opening = inp.fixed[w]?.[i];
    assert(opening, `Нет проёма fixed[${w}][${i}]`);
    const room = findRoomFn(inp.rooms, inp.level, w, opening);
    assert(room && typeof room.use === 'string', `findRoom не вернул комнату для [${w}][${i}]`);
    return {
      wall: w + 1,
      opening: i + 1,
      living: room.use === 'living',
      shift: Math.round(row.shifts?.[k] ?? 0),
      sill: Math.round(row.sills?.[k] ?? 0),
    };
  });
  const nonLiving = changes.filter((ch) => !ch.living).length;
  assert.equal(
    nonLiving,
    row.extra,
    `Число не-living окон (${nonLiving}) не совпадает с row.extra (${row.extra})`
  );
  return changes;
}

function formatAction(row) {
  if (!row) return 'Отказ';
  const bits = [describe(row.repair)];
  if (hasNonZero(row.shifts)) bits.push('сдвиг центра');
  if (hasNonZero(row.sills)) bits.push('подоконник');
  return bits.join(' · ');
}

function formatMethodEntry(row, project, baseA, findRoomFn) {
  if (!row || !row.ok) {
    return { ok: false, a: baseA, extra: 0, action: 'Отказ', changes: [] };
  }
  return {
    ok: true,
    a: row.a,
    extra: row.extra,
    action: formatAction(row),
    changes: formatChanges(project, row, findRoomFn),
  };
}

function rowMeta(row, baseA) {
  if (!row || !row.ok) {
    return { ok: false, a: baseA, extra: 0, hasShift: false, hasSill: false, hash: null };
  }
  return {
    ok: true,
    a: row.a,
    extra: row.extra,
    hasShift: hasNonZero(row.shifts),
    hasSill: hasNonZero(row.sills),
    hash: row.hash || null,
  };
}

function collectFailureReasons(item, doc, indices, collectDetailsFn) {
  const out = [];
  if (!doc || !Array.isArray(doc.rows) || doc.rows.length === 0) {
    const blocked = side(doc || { base: { a: 0 }, blocked: {}, rows: [] }, undefined, [], {});
    if (blocked.reason) out.push(blocked.reason);
    return out;
  }
  const failed = [...new Set(indices.filter((i) => Number.isInteger(i) && doc.rows[i] && !doc.rows[i].ok))];
  if (failed.length === 0) return out;
  const dummyScores = doc.rows.map(() => ({ ok: null, decor: null }));
  const details = collectDetailsFn([item], () => ({ ...doc, rows: failed.map((i) => doc.rows[i]) }))[item.id] || [];
  for (let k = 0; k < failed.length; k++) {
    const idx = failed[k];
    const info = side(doc, idx, dummyScores, details[k] || {});
    if (info.reason) out.push(info.reason);
  }
  return out;
}

export function buildFrame(item, opts = {}) {
  const {
    oldLabeled,
    cleanRows,
    newDoc,
    order,
    renderFn = render,
    projectForFn = projectFor,
    collectDetailsFn = collectDetails,
    priorFn = prior,
    findRoomFn = findRoom,
  } = opts;

  const { id, project } = item;
  const baseA = newDoc?.base?.a ?? oldLabeled?.base?.a ?? 0;
  const oldPossible = (oldLabeled?.rows || []).some((r) => r.ok === true);
  const newPossible = (newDoc?.rows || []).some((r) => r.ok === true);
  const possible = oldPossible || newPossible;

  const oldSeq2 = priorFn(cleanRows, oldLabeled.rows, 2);
  const oldWin2 = oldSeq2.length && oldLabeled.rows[oldSeq2.at(-1)]?.ok ? oldLabeled.rows[oldSeq2.at(-1)] : null;

  const oldSeq4 = priorFn(cleanRows, oldLabeled.rows, 4);
  const oldWin4 = oldSeq4.length && oldLabeled.rows[oldSeq4.at(-1)]?.ok ? oldLabeled.rows[oldSeq4.at(-1)] : null;

  let ruleWin = oldWin2;
  let netWin = oldWin2;
  let ruleTried = [];
  let netTried = [];
  if (!oldWin2) {
    const rPick = pickFromOrder(newDoc.rows || [], order?.rule || [], 2);
    const nPick = pickFromOrder(newDoc.rows || [], order?.net || [], 2);
    ruleTried = rPick.tried;
    netTried = nPick.tried;
    ruleWin = rPick.winIdx >= 0 ? newDoc.rows[rPick.winIdx] : null;
    netWin = nPick.winIdx >= 0 ? newDoc.rows[nPick.winIdx] : null;
  }

  const bestPick = pickBest(oldLabeled.rows || [], newDoc.rows || []);
  const bestWin = bestPick ? bestPick.row : null;

  // Deduplicated rendering by row.hash (or 'source')
  const cache = new Map();
  function renderFor(row) {
    const key = row && row.ok ? `ok:${row.hash || JSON.stringify(row.changes)}` : 'source';
    if (!cache.has(key)) {
      const next = row && row.ok ? projectForFn(project, row) : project;
      cache.set(key, renderFn(id, project, next));
    }
    return cache.get(key);
  }

  const rOld = renderFor(oldWin2);
  const rRule = renderFor(ruleWin);
  const rNet = renderFor(netWin);
  const rBest = renderFor(bestWin);

  const walls = rOld.map(({ wall, old: srcImg, best: oldImg }, i) => {
    assert(rRule[i].wall === wall && rNet[i].wall === wall && rBest[i].wall === wall);
    return {
      wall,
      source: srcImg,
      old: oldWin2 ? oldImg : srcImg,
      rule: ruleWin ? rRule[i].best : srcImg,
      net: netWin ? rNet[i].best : srcImg,
      best: bestWin ? rBest[i].best : srcImg,
    };
  });

  const issueSet = new Set();
  if (!oldWin2) {
    for (const r of collectFailureReasons(item, oldLabeled, oldSeq2, collectDetailsFn)) {
      issueSet.add(`Прежний набор — ${r}`);
    }
    const newTried = [...new Set([...ruleTried, ...netTried])];
    const hasFailedNew = newTried.some((idx) => newDoc.rows?.[idx] && !newDoc.rows[idx].ok);
    if (!newDoc.rows?.length || hasFailedNew) {
      for (const r of collectFailureReasons(item, newDoc, newTried, collectDetailsFn)) {
        issueSet.add(`Новое меню — ${r}`);
      }
    }
  }

  const caseData = {
    id,
    baseA,
    oldPossible,
    possible,
    methods: {
      old: formatMethodEntry(oldWin2, project, baseA, findRoomFn),
      rule: formatMethodEntry(ruleWin, project, baseA, findRoomFn),
      net: formatMethodEntry(netWin, project, baseA, findRoomFn),
      best: formatMethodEntry(bestWin, project, baseA, findRoomFn),
    },
    issues: [...issueSet],
    walls,
  };

  const metrics = {
    id,
    baseA,
    oldPossible,
    possible,
    old: rowMeta(oldWin2, baseA),
    old4: rowMeta(oldWin4, baseA),
    rule: rowMeta(ruleWin, baseA),
    net: rowMeta(netWin, baseA),
    best: rowMeta(bestWin, baseA),
  };

  return { id, caseData, metrics };
}

function summarizeMethod(frames, key) {
  const n = frames.length;
  const list = frames.map((f) => ({ id: f.id, ...f.metrics[key] }));
  const okList = list.filter((x) => x.ok);
  const meanA = n ? list.reduce((s, x) => s + x.a, 0) / n : 0;
  const totalExtra = okList.reduce((s, x) => s + x.extra, 0);
  return {
    full: okList.length,
    meanA,
    extra: totalExtra,
    meanExtra: okList.length ? totalExtra / okList.length : 0,
    withoutExtra: okList.filter((x) => x.extra === 0).length,
    withoutShift: okList.filter((x) => !x.hasShift).length,
    withoutSill: okList.filter((x) => !x.hasSill).length,
    withoutAllThree: okList.filter((x) => x.extra === 0 && !x.hasShift && !x.hasSill).length,
    fullIds: okList.map((x) => x.id),
  };
}

function pairedCompare(frames, aKey, bKey) {
  const wins = [];
  const losses = [];
  let ties = 0;
  for (const f of frames) {
    const a = f.metrics[aKey].ok;
    const b = f.metrics[bKey].ok;
    if (a && !b) wins.push(f.id);
    else if (!a && b) losses.push(f.id);
    else ties += 1;
  }
  return { wins, losses, ties };
}

export function assembleResults(frames) {
  assert(Array.isArray(frames) && frames.length > 0, 'Нет фреймов для сборки');
  const sorted = [...frames].sort((a, b) => a.id.localeCompare(b.id));
  const methods = Object.fromEntries(SUMMARY_METHODS.map((k) => [k, summarizeMethod(sorted, k)]));
  const results = {
    count: sorted.length,
    oldPossible: sorted.filter((f) => f.metrics.oldPossible).length,
    possible: sorted.filter((f) => f.metrics.possible).length,
    methods,
    paired: {
      netVsRule: pairedCompare(sorted, 'net', 'rule'),
      netVsOld: pairedCompare(sorted, 'net', 'old'),
      netVsOld4: pairedCompare(sorted, 'net', 'old4'),
    },
  };
  const gallery = { cases: sorted.map((f) => f.caseData) };
  return { gallery, results };
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const [step, partStr = '0', totalStr = '1'] = process.argv.slice(2);
  const items = panel();
  assert.equal(items.length, 48);

  if (step === 'frames') {
    const part = Number(partStr);
    const total = Number(totalStr);
    assert(Number.isInteger(total) && Number.isInteger(part) && part >= 0 && part < total);
    const orders = read(`${root}order.json`);
    mkdirSync(`${root}frames`, { recursive: true });
    for (let i = 0; i < items.length; i++) {
      if (i % total !== part) continue;
      const item = items[i];
      const outPath = `${root}frames/${item.id}.json`;
      assert(!existsSync(outPath), `Файл уже существует: ${outPath}`);
      const oldLabeled = oldDoc(item.id);
      const clean = enrich(item, menu(item));
      const newDoc = read(`${root}test/${item.id}.json`);
      assert.equal(newDoc.id, item.id);
      const frame = buildFrame(item, {
        oldLabeled,
        cleanRows: clean.rows,
        newDoc,
        order: orders[item.id],
      });
      save(outPath, frame);
      console.log(item.id, frame.metrics.net.ok ? 'net:ok' : 'net:fail');
    }
  } else if (step === 'assemble') {
    const frames = items.map((item) => read(`${root}frames/${item.id}.json`));
    assert.equal(frames.length, 48);
    const { gallery, results } = assembleResults(frames);
    save(`${root}gallery.json`, gallery);
    save(`${root}results.json`, results);
    console.log(
      `GF8.31 assembled: ${results.count} houses, net=${results.methods.net.full}, best=${results.methods.best.full}`
    );
  } else {
    throw new Error(`Unknown step: ${step} (expected 'frames' or 'assemble')`);
  }
}
