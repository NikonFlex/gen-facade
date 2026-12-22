import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const ROOT = process.cwd();
const PANELS = ['', 'transfer', 'fine', 'reference', 'reference/transfer', 'reference/fine'];

async function loadDual() {
  return import(pathToFileURL(path.join(ROOT, 'tools/hybrid/gf7/gallery/dual.mjs')).href);
}

function writeSixPanels(rootDir, skip = null) {
  for (const rel of PANELS) {
    if (rel === skip) continue;
    const dir = rel ? path.join(rootDir, rel) : rootDir;
    fs.mkdirSync(dir, { recursive: true });
    const payload = {
      summary: `sum:${rel || 'root'}`,
      methods: [{ id: 'agent', label: 'A', mean: 1, improved: 1 }],
      houses: [{ id: 'h01', title: 't', extra: { nested: [1, 2, 3] } }],
    };
    fs.writeFileSync(path.join(dir, 'data.json'), JSON.stringify(payload, null, 2));
  }
}

test('buildDual refuses before any writes when a panel data.json is missing', async () => {
  const { buildDual } = await loadDual();
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'gf7dual-miss-'));
  try {
    const outDir = path.join(tmpDir, 'web');
    const stubStudio = path.join(tmpDir, 'studio.html');
    fs.writeFileSync(stubStudio, '<!doctype html><title>Stub</title>');
    writeSixPanels(outDir, 'reference/fine');

    await assert.throws(() => buildDual({ out: outDir, studio: stubStudio }), /missing_input|invalid_schema/);

    // Ensure no UI files were written and existing data.json has no precisionLink
    assert.equal(fs.existsSync(path.join(outDir, 'index.html')), false);
    const rootData = JSON.parse(fs.readFileSync(path.join(outDir, 'data.json'), 'utf8'));
    assert.equal('precisionLink' in rootData, false);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test('buildDual builds all 6 panels, sets exact relative precisionLinks, preserves other fields, and is idempotent', async () => {
  const { buildDual } = await loadDual();
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'gf7dual-ok-'));
  try {
    const outDir = path.join(tmpDir, 'web');
    const stubStudio = path.join(tmpDir, 'studio.html');
    fs.writeFileSync(stubStudio, '<!doctype html><title>Stub</title>');
    writeSixPanels(outDir);

    const expectedLinks = {
      '': 'reference/',
      transfer: '../reference/transfer/',
      fine: '../reference/fine/',
      reference: '../',
      'reference/transfer': '../../transfer/',
      'reference/fine': '../../fine/',
    };

    const run1 = buildDual({ out: outDir, studio: stubStudio });
    assert.equal(run1.panels.length, 6);

    for (const rel of PANELS) {
      const dir = rel ? path.join(outDir, rel) : outDir;
      assert.ok(fs.existsSync(path.join(dir, 'index.html')), `missing index.html in ${rel}`);
      assert.ok(fs.existsSync(path.join(dir, 'studio/index.html')), `missing studio in ${rel}`);
      const d = JSON.parse(fs.readFileSync(path.join(dir, 'data.json'), 'utf8'));
      assert.equal(d.precisionLink, expectedLinks[rel], `wrong link for ${rel}`);
      assert.equal(d.precision, rel.startsWith('reference') ? 'reference' : 'int8', `wrong precision for ${rel}`);
      assert.equal(path.isAbsolute(d.precisionLink), false);
      assert.equal(d.summary, `sum:${rel || 'root'}`);
      assert.deepEqual(d.houses[0].extra, { nested: [1, 2, 3] });
    }

    // Rebuild again -> exact same result
    const run2 = buildDual({ out: outDir, studio: stubStudio });
    assert.equal(run2.panels.length, 6);
    for (const rel of PANELS) {
      const dir = rel ? path.join(outDir, rel) : outDir;
      const d = JSON.parse(fs.readFileSync(path.join(dir, 'data.json'), 'utf8'));
      assert.equal(d.precisionLink, expectedLinks[rel]);
    }
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});
