import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { refusal } from './schema.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const DEFAULT_STUDIO = '/root/dev/gf40/outputs/final431/source/studio/index.html';
const DEFAULT_OUT = 'outputs/gf6/web';
const STATIC_FILES = ['index.html', 'styles.css', 'schema.mjs', 'state.mjs', 'trajectory.mjs', 'windiff.mjs', 'viewport.mjs', 'app.mjs'];

function dirSizeBytes(dir) {
  let total = 0;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    total += entry.isDirectory() ? dirSizeBytes(full) : fs.statSync(full).size;
  }
  return total;
}

export function buildGallery(options = {}) {
  const root = process.cwd();
  const outDir = path.resolve(root, options.out || DEFAULT_OUT);
  const studioPath = path.resolve(root, options.studio || DEFAULT_STUDIO);

  if (!fs.existsSync(studioPath)) {
    throw refusal('missing_input', `studio file not found: ${studioPath}`);
  }

  fs.mkdirSync(path.join(outDir, 'studio'), { recursive: true });
  fs.copyFileSync(studioPath, path.join(outDir, 'studio/index.html'));
  for (const name of STATIC_FILES) {
    fs.copyFileSync(path.join(HERE, name), path.join(outDir, name));
  }

  return { outDir, totalBytes: dirSizeBytes(outDir) };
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
  const report = buildGallery(parseArgs(process.argv.slice(2)));
  const mb = (report.totalBytes / (1024 * 1024)).toFixed(2);
  console.log(`GF6 gallery built: ${report.outDir} (${mb} MB, data.json untouched)`);
}
