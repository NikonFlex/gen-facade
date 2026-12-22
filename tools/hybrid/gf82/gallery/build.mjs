import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const GF8_GALLERY = path.resolve(HERE, '../../gf8/gallery');
const DEFAULT_STUDIO = '/root/dev/gf40/outputs/final431/source/studio/index.html';
const DEFAULT_OUT = 'outputs/gf82/web';
const LOCAL_FILES = ['index.html', 'styles.css', 'schema.mjs', 'state.mjs', 'app.mjs'];
const REUSED_GF8_FILES = ['viewport.mjs', 'patch.mjs'];

export function buildGallery(options = {}) {
  const root = process.cwd();
  const outDir = path.resolve(root, options.out || DEFAULT_OUT);
  const studioPath = path.resolve(root, options.studio || DEFAULT_STUDIO);

  if (!fs.existsSync(studioPath)) {
    throw new Error(`Studio file not found: ${studioPath}`);
  }

  fs.mkdirSync(path.join(outDir, 'studio'), { recursive: true });
  fs.copyFileSync(studioPath, path.join(outDir, 'studio/index.html'));
  for (const name of LOCAL_FILES) {
    fs.copyFileSync(path.join(HERE, name), path.join(outDir, name));
  }
  for (const name of REUSED_GF8_FILES) {
    fs.copyFileSync(path.join(GF8_GALLERY, name), path.join(outDir, name));
  }
  return { outDir };
}

function parseArgs(argv) {
  const opts = {};
  for (let i = 0; i < argv.length; i++) {
    const key = argv[i];
    if (key.startsWith('--') && i + 1 < argv.length) opts[key.slice(2)] = argv[++i];
  }
  return opts;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const args = parseArgs(process.argv.slice(2));
  const report = buildGallery(args);
  process.stdout.write(`GF8.2 gallery built: ${report.outDir} (data.json untouched)\n`);
}
