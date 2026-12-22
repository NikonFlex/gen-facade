import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { applyPatch, computePatch } from './patch.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const DEFAULT_STUDIO = '/root/dev/gf40/outputs/final431/source/studio/index.html';
const DEFAULT_OUT = 'outputs/gf8/web';
const DEFAULT_ROWS = 'outputs/gf8/rows';
const DEFAULT_STATS = 'outputs/gf8/stats.json';
const DEFAULT_HOUSES = 'outputs/gf7/series471/source/houses';
const STATIC_FILES = ['index.html', 'styles.css', 'schema.mjs', 'patch.mjs', 'state.mjs', 'viewport.mjs', 'app.mjs'];

function writeJsonAtomic(filePath, payload) {
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  const tmp = `${filePath}.${process.pid}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(payload), 'utf8');
  fs.renameSync(tmp, filePath);
}

export function buildGalleryData(opts) {
  const { outDir, studioPath, stats, houseRows, projectsById, actions, applyAction } = opts;
  if (!fs.existsSync(studioPath)) {
    throw new Error(`Studio file not found: ${studioPath}`);
  }

  const actionsById = new Map(actions.map((a) => [a.id, a]));
  const houses = houseRows.map((hRow) => {
    const info = projectsById[hRow.id];
    if (!info?.project) {
      throw new Error(`Missing base project for ${hRow.id}`);
    }
    const entries = {};
    for (const r of hRow.rows) {
      if (r.ok && r.changed) {
        const act = actionsById.get(r.id);
        const nextProj = applyAction(structuredClone(info.project), act);
        const patch = computePatch(info.project, nextProj);
        const restored = applyPatch(info.project, patch);
        if (
          JSON.stringify(restored.input) !== JSON.stringify(nextProj.input) ||
          JSON.stringify(restored.yard) !== JSON.stringify(nextProj.yard)
        ) {
          throw new Error(`Patch round-trip mismatch for ${hRow.id}/${r.id}`);
        }
        entries[r.id] = {
          ok: true,
          changed: true,
          reason: '',
          patch,
          signals: r.signals || {},
        };
      } else {
        entries[r.id] = {
          ok: Boolean(r.ok),
          changed: false,
          reason: r.reason || (r.ok ? 'no-effect' : 'refused'),
        };
      }
    }
    return {
      id: hRow.id,
      title: info.title || hRow.id,
      base: {
        project: info.project,
        signals: hRow.base?.signals || {},
      },
      entries,
    };
  });

  const families = Object.keys(stats.byFamily || {}).sort();
  const payload = {
    summary: {
      housesCount: stats.housesCount,
      actionsCount: stats.actionsCount,
      familiesCount: families.length,
      workingActionsCount: stats.workingActionsCount,
      actionsCoverageGe24: stats.actionsCoverageGe24,
    },
    families,
    actions: stats.actions.map((a) => ({
      id: a.id,
      family: a.family,
      label: a.label,
      coverage: a.coverage,
      refusedCount: a.refusedCount,
      reasons: a.reasons || {},
    })),
    houses,
  };

  fs.mkdirSync(path.join(outDir, 'studio'), { recursive: true });
  fs.copyFileSync(studioPath, path.join(outDir, 'studio/index.html'));
  for (const name of STATIC_FILES) {
    fs.copyFileSync(path.join(HERE, name), path.join(outDir, name));
  }
  const dataPath = path.join(outDir, 'data.json');
  writeJsonAtomic(dataPath, payload);
  return { outDir, dataBytes: fs.statSync(dataPath).size };
}

function parseCliArgs(argv) {
  const opts = {};
  for (let i = 0; i < argv.length; i++) {
    const key = argv[i];
    if (key.startsWith('--') && i + 1 < argv.length) {
      opts[key.slice(2)] = argv[++i];
    }
  }
  return opts;
}

async function runCli() {
  const args = parseCliArgs(process.argv.slice(2));
  const root = process.cwd();
  const outDir = path.resolve(root, args.out || DEFAULT_OUT);
  const rowsDir = path.resolve(root, args.rows || DEFAULT_ROWS);
  const statsPath = path.resolve(root, args.stats || DEFAULT_STATS);
  const housesDir = path.resolve(root, args.houses || DEFAULT_HOUSES);
  const studioPath = path.resolve(root, args.studio || DEFAULT_STUDIO);

  const { ACTIONS, applyAction } = await import('../actions.mjs');
  const stats = JSON.parse(fs.readFileSync(statsPath, 'utf8'));
  const files = fs.readdirSync(rowsDir).filter((f) => f.endsWith('.json')).sort();
  const houseRows = files.map((f) => JSON.parse(fs.readFileSync(path.join(rowsDir, f), 'utf8')));

  const projectsById = {};
  for (const hRow of houseRows) {
    const hDir = path.join(housesDir, hRow.id);
    const project = JSON.parse(fs.readFileSync(path.join(hDir, 'project.json'), 'utf8'));
    const cardPath = path.join(hDir, 'card.json');
    let title = hRow.id;
    if (fs.existsSync(cardPath)) {
      const c = JSON.parse(fs.readFileSync(cardPath, 'utf8'));
      title = c.label ? `${hRow.id} · ${c.label}` : hRow.id;
    }
    projectsById[hRow.id] = { project, title };
  }

  const report = buildGalleryData({
    outDir,
    studioPath,
    stats,
    houseRows,
    projectsById,
    actions: ACTIONS,
    applyAction,
  });
  const mb = (report.dataBytes / (1024 * 1024)).toFixed(2);
  process.stdout.write(`GF8 gallery built: ${report.outDir} (data.json ${mb} MB)\n`);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  runCli().catch((err) => {
    process.stderr.write(`${err?.stack ?? err}\n`);
    process.exit(1);
  });
}
