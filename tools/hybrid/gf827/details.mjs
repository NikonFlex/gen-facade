import {root, panel, projectFor} from './run.mjs';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';

const {diagnose} = await import('../gf826/details.mjs');
const {TARGET_REASON} = await import('../gf823/details.mjs');
const {generate} = await import('../fresh/synth/core.mjs');
const {lib, read} = await import('../gf88/scan.mjs');
const {save} = await import('../gf82/run.mjs');

const defaultBuild = p => generate(lib, structuredClone(p.input));
const needsDiagnose = reason => reason === TARGET_REASON || reason.split('; ').includes('геометрия');

export {diagnose};

export function collectDetails(items, readDoc, {build = defaultBuild, projectForFn = projectFor, diagnoseFn = diagnose} = {}) {
  const details = {};
  for (const item of items) {
    const doc = readDoc(item);
    assert.equal(doc.id, item.id, `id mismatch for ${item.id}`);
    assert.equal(doc.key, item.key, `key mismatch for ${item.id}`);
    assert(Array.isArray(doc.rows), `rows must be array for ${item.id}`);
    let base;
    details[item.id] = doc.rows.map((row, index) => {
      const reason = String(row.reason ?? '');
      if (!needsDiagnose(reason)) return {index, reason};
      base ??= build(item.project);
      const next = build(projectForFn(item.project, row));
      return {index, reason, ...diagnoseFn(base, next, reason)};
    });
  }
  return details;
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const items = panel();
  assert.equal(items.length, 96, `Expected 96 houses in panel, got ${items.length}`);
  const details = collectDetails(items, item => read(`${root}test/${item.id}.json`));
  save(`${root}details.json`, details);
}
