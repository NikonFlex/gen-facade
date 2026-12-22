import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { applyPatch, computePatch } from '../gallery/patch.mjs';

const DEFAULT_WEB_DIR = 'outputs/gf8-linked/web';
const DEFAULT_BUNDLE_DIR = 'outputs/gf8-linked/bundle';
const BUNDLE_ID = 'bundle';
const BUNDLE_FAMILY = 'combo';
const BUNDLE_LABEL = 'Дерево у входа и новая крыша';
const ROOF_RU = Object.freeze({
  flat: 'плоская крыша',
  shed: 'односкатная крыша',
  hip: 'вальмовая крыша',
  gable: 'двускатная крыша',
});

function writeAtomic(filePath, content) {
  const tmp = `${filePath}.${process.pid}.tmp`;
  fs.writeFileSync(tmp, content, 'utf8');
  fs.renameSync(tmp, filePath);
}

function countWindowNotes(checks) {
  if (!Array.isArray(checks)) return 0;
  return checks.reduce((acc, v) => acc + (Number(v) || 0), 0);
}

function drainText(covered) {
  return covered
    ? 'Проверка водостока подтвердила, что выпуски есть на всех нижних кромках (приближённо).'
    : 'Проверка водостока не подтвердила выпуски на всех нижних кромках (приближённо).';
}

function formatFailures(candidates) {
  const failed = (candidates || []).filter((c) => !c.ok && c.reason);
  const unique = [...new Set(failed.map((c) => String(c.reason).trim()).filter(Boolean))];
  return unique.join(', ');
}

function buildBundleNote(bundleRow) {
  const failText = formatFailures(bundleRow.candidates);
  if (bundleRow.winner === null || !bundleRow.project) {
    const why = failText ? ` Причины: ${failText}.` : '';
    return `Ни одно из двух условий не выполнено.${why} Выполнен откат, исходный дом сохранён.`;
  }

  const win = bundleRow.candidates[bundleRow.winner];
  const roofName = win.roof ? (ROOF_RU[win.roof] || win.roof) : null;
  const notesCount = countWindowNotes(win.checks);
  const notesText = notesCount > 0
    ? `Унаследованные замечания по окнам (${notesCount}).`
    : 'Унаследованных замечаний по окнам нет.';
  const dText = drainText(Boolean(win.covered));

  if (win.goals === 2) {
    return `Выполнены оба условия (${roofName || 'новая крыша'} и деревянный акцент у входа). ${notesText} ${dText}`;
  }

  const what = roofName
    ? `только ${roofName}, без дерева у входа`
    : win.wood
      ? 'только деревянный акцент у входа, без новой крыши'
      : 'одно из условий';
  const missing = failText ? ` Не удалось совместить (${failText}).` : '';
  return `Выполнено частично (${what}).${missing} ${notesText} ${dText}`;
}

function replaceRenderStats(app, replacement) {
  const start = app.indexOf('function renderStats() {');
  if (start < 0) return app;
  let depth = 0;
  let end = -1;
  for (let i = app.indexOf('{', start); i < app.length; i++) {
    if (app[i] === '{') depth += 1;
    else if (app[i] === '}') {
      depth -= 1;
      if (depth === 0) {
        end = i + 1;
        break;
      }
    }
  }
  if (end < 0) return app;
  return app.slice(0, start) + replacement + app.slice(end);
}

function patchUiFiles(webDir) {
  const htmlPath = path.join(webDir, 'index.html');
  if (fs.existsSync(htmlPath)) {
    const headerText = 'Первые пять команд проверяем прямо и после доработки. Для двойной просьбы отдельно считаем дома, где выполнены оба пожелания. Исследовательские варианты требуют архитектурной проверки.';
    const html = fs.readFileSync(htmlPath, 'utf8');
    const updated = html.replace(
      /<p class="task-line">[\s\S]*?<\/p>/,
      `<p class="task-line">${headerText}</p>`
    );
    if (updated !== html) writeAtomic(htmlPath, updated);
  }

  const schemaPath = path.join(webDir, 'schema.mjs');
  if (fs.existsSync(schemaPath)) {
    let schema = fs.readFileSync(schemaPath, 'utf8');
    if (!schema.includes("combo: 'Составная просьба'")) {
      schema = schema.replace(
        'export const FAMILY_LABELS = Object.freeze({',
        "export const FAMILY_LABELS = Object.freeze({\n  combo: 'Составная просьба',"
      );
      writeAtomic(schemaPath, schema);
    }
  }

  const appPath = path.join(webDir, 'app.mjs');
  if (fs.existsSync(appPath)) {
    let app = fs.readFileSync(appPath, 'utf8');
    if (!app.includes('bundleFullOk')) {
      app = replaceRenderStats(
        app,
        `function renderStats() {
  const s = data.summary;
  el('heroStats').innerHTML = \`
    <span class="pill">Сразу \${s.directOk}/\${s.totalJobs}</span>
    <span class="pill">С учётом доработок \${s.linkedOk}/\${s.totalJobs}</span>
    <span class="pill">Полных заявок \${s.bundleFullOk}/\${s.housesCount}</span>
    <span class="pill pill-muted">Домов \${s.housesCount}</span>
  \`;
}`
      );
    }
    if (!app.includes('entry.bundleMetrics')) {
      app = app.replace(
        "renderMetrics(el('afterMetrics'), afterSignals, house.base.signals);",
        `if (action.id === 'bundle' && entry.bundleMetrics) {
    const bm = entry.bundleMetrics;
    const drainVal = bm.covered === null ? '—' : (bm.covered ? 'да' : 'не подтверждено');
    const checksVal = bm.checks === null ? '—' : String(bm.checks);
    el('afterMetrics').innerHTML = \`
      <div class="metric"><span>Пожеланий</span><strong>\${bm.goals}/2</strong><small>цель</small></div>
      <div class="metric"><span>Рекомендаций</span><strong>\${bm.score}/5</strong><small>проверки</small></div>
      <div class="metric"><span>Замечания по окнам</span><strong>\${checksVal}</strong><small>унаследованные</small></div>
      <div class="metric"><span>Выпуски</span><strong class="metric-text">\${drainVal}</strong><small>приближённо</small></div>
    \`;
  } else {
    renderMetrics(el('afterMetrics'), afterSignals, house.base.signals);
  }`
      );
    }
    if (!app.includes("entry.bundleStatus === 'partial'")) {
      app = app.replace(
        "afterBadge.textContent = 'Применено';",
        `afterBadge.textContent = entry.bundleStatus === 'full' ? 'Оба пожелания' : entry.bundleStatus === 'partial' ? 'Частично' : 'Применено';`
      );
      app = app.replace(
        "badge.textContent = 'Изменило проект';",
        `badge.textContent = entry.bundleStatus === 'full' ? 'Оба пожелания' : entry.bundleStatus === 'partial' ? 'Частично' : 'Изменило проект';`
      );
      app = app.replace(
        "afterBadge.textContent = 'Исходник сохранён';",
        `afterBadge.textContent = entry.bundleStatus === 'none' ? 'Откат' : 'Исходник сохранён';`
      );
    }
    writeAtomic(appPath, app);
  }
}

export function addBundleCard({ webDir, bundleDir }) {
  const dataPath = path.join(webDir, 'data.json');
  if (!fs.existsSync(dataPath)) {
    throw new Error(`Missing web data.json: ${dataPath}`);
  }
  const data = JSON.parse(fs.readFileSync(dataPath, 'utf8'));

  let fullOk = 0;
  let partialOk = 0;
  let noneCount = 0;
  const reasons = {};

  for (const house of data.houses) {
    const bPath = path.join(bundleDir, `${house.id}.json`);
    if (!fs.existsSync(bPath)) {
      throw new Error(`Missing bundle file for ${house.id}: ${bPath}`);
    }
    const bRow = JSON.parse(fs.readFileSync(bPath, 'utf8'));
    if (bRow.id !== house.id) {
      throw new Error(`Bundle id mismatch in ${bPath}: got ${bRow.id}`);
    }

    const note = buildBundleNote(bRow);
    const hasWinner = bRow.winner !== null && bRow.project;
    if (!hasWinner) {
      noneCount += 1;
      const failKey = formatFailures(bRow.candidates) || 'откат к исходнику';
      reasons[failKey] = (reasons[failKey] || 0) + 1;
      house.entries[BUNDLE_ID] = {
        ok: false,
        changed: false,
        bundleStatus: 'none',
        bundleMetrics: { goals: 0, score: 0, checks: null, covered: null },
        reason: note,
        note,
      };
      continue;
    }

    const win = bRow.candidates[bRow.winner];
    const isFull = win.goals === 2;
    if (isFull) fullOk += 1;
    else partialOk += 1;

    const patch = computePatch(house.base.project, bRow.project);
    const restored = applyPatch(house.base.project, patch);
    if (
      JSON.stringify(restored.input) !== JSON.stringify(bRow.project.input) ||
      JSON.stringify(restored.yard) !== JSON.stringify(bRow.project.yard)
    ) {
      throw new Error(`Bundle patch round-trip mismatch for ${house.id}`);
    }

    house.entries[BUNDLE_ID] = {
      ok: true,
      changed: true,
      bundleStatus: isFull ? 'full' : 'partial',
      bundleMetrics: {
        goals: Number(win.goals) || 0,
        score: Number(win.score) || 0,
        checks: countWindowNotes(win.checks),
        covered: Boolean(win.covered),
      },
      reason: '',
      note,
      patch,
      signals: {},
    };
  }

  // Idempotent update of families and actions (no duplicates)
  const families = new Set(data.families || []);
  families.add(BUNDLE_FAMILY);
  data.families = [...families];

  const actionEntry = {
    id: BUNDLE_ID,
    family: BUNDLE_FAMILY,
    label: BUNDLE_LABEL,
    coverage: fullOk,
    refusedCount: partialOk + noneCount,
    partialCount: partialOk,
    reasons,
  };
  const existingIdx = data.actions.findIndex((a) => a.id === BUNDLE_ID);
  if (existingIdx >= 0) data.actions[existingIdx] = actionEntry;
  else data.actions.push(actionEntry);

  data.summary = {
    ...data.summary,
    bundleFullOk: fullOk,
    bundlePartialOk: partialOk,
    bundleNone: noneCount,
    actionsCount: data.actions.length,
    familiesCount: data.families.length,
  };

  writeAtomic(dataPath, JSON.stringify(data));
  patchUiFiles(webDir);
  return { fullOk, partialOk, noneCount, totalHouses: data.houses.length };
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
  const webDir = path.resolve(process.cwd(), args.web || DEFAULT_WEB_DIR);
  const bundleDir = path.resolve(process.cwd(), args.bundle || DEFAULT_BUNDLE_DIR);
  const res = addBundleCard({ webDir, bundleDir });
  process.stdout.write(
    `GF8 bundle card added: full=${res.fullOk}/${res.totalHouses}, partial=${res.partialOk}, none=${res.noneCount}\n`
  );
}
