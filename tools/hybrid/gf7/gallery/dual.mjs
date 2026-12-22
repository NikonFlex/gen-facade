import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { buildGallery } from './build.mjs';
import { refusal } from './schema.mjs';

const DEFAULT_OUT = 'outputs/gf7/web';
const PANEL_PAIRS = Object.freeze([
  ['', 'reference'],
  ['transfer', 'reference/transfer'],
  ['fine', 'reference/fine'],
]);

function panelDir(rootOut, rel) {
  return rel ? path.join(rootOut, rel) : rootOut;
}

function relativeLink(fromDir, toDir) {
  const raw = path.relative(fromDir, toDir).split(path.sep).join('/');
  return raw ? `${raw}/` : './';
}

function writeJsonAtomic(filePath, payload) {
  const tmp = `${filePath}.${process.pid}.tmp`;
  fs.writeFileSync(tmp, `${JSON.stringify(payload, null, 2)}\n`, 'utf8');
  fs.renameSync(tmp, filePath);
}

function loadAllPanelData(rootOut) {
  const loaded = [];
  for (const [int8Rel, refRel] of PANEL_PAIRS) {
    for (const [rel, peerRel, precision] of [[int8Rel, refRel, 'int8'], [refRel, int8Rel, 'reference']]) {
      const dir = panelDir(rootOut, rel);
      const dataPath = path.join(dir, 'data.json');
      if (!fs.existsSync(dataPath)) {
        throw refusal('missing_input', `missing panel data.json: ${dataPath}`);
      }
      let parsed;
      try {
        parsed = JSON.parse(fs.readFileSync(dataPath, 'utf8'));
      } catch (err) {
        throw refusal('invalid_schema', `invalid JSON in ${dataPath}: ${err.message}`);
      }
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
        throw refusal('invalid_schema', `data.json must be an object: ${dataPath}`);
      }
      const peerDir = panelDir(rootOut, peerRel);
      loaded.push({ rel, dir, dataPath, parsed, precision, link: relativeLink(dir, peerDir) });
    }
  }
  return loaded;
}

export function buildDual(options = {}) {
  const root = process.cwd();
  const rootOut = path.resolve(root, options.out || DEFAULT_OUT);
  const studio = options.studio ? path.resolve(root, options.studio) : undefined;

  // Validate all 6 data.json files BEFORE any write or asset copy
  const panels = loadAllPanelData(rootOut);

  for (const item of panels) {
    const buildOpts = studio ? { out: item.dir, studio } : { out: item.dir };
    buildGallery(buildOpts);
  }
  for (const item of panels) {
    writeJsonAtomic(item.dataPath, {
      ...item.parsed,
      precision: item.precision,
      precisionLink: item.link,
    });
  }
  return {
    rootOut,
    panels: panels.map((p) => ({ panel: p.rel, precision: p.precision, precisionLink: p.link })),
  };
}

function parseArgs(argv) {
  const opts = {};
  for (let i = 0; i < argv.length; i++) {
    const key = argv[i];
    if (key.startsWith('--') && i + 1 < argv.length) {
      opts[key.slice(2)] = argv[++i];
    }
  }
  return opts;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const report = buildDual(parseArgs(process.argv.slice(2)));
  console.log(`GF7 dual gallery built: ${report.rootOut} (${report.panels.length} panels linked)`);
}
