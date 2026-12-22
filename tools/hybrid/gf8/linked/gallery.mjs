import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { buildGalleryData } from '../gallery/build.mjs';

const DEFAULT_ROWS = 'outputs/gf8-linked/rows';
const DEFAULT_HOUSES = 'outputs/gf7/series471/source/houses';
const DEFAULT_OUT = 'outputs/gf8-linked/web';
const DEFAULT_STUDIO = '/root/dev/gf40/outputs/final431/source/studio/index.html';

const TARGET_META = Object.freeze([
  { id: 'flat', family: 'roof', label: 'Плоская крыша' },
  { id: 'hip', family: 'roof', label: 'Вальмовая крыша' },
  { id: 'shed', family: 'roof', label: 'Односкатная крыша' },
  { id: 'gable', family: 'roof', label: 'Двускатная крыша' },
  { id: 'wood', family: 'secondary', label: 'Деревянный акцент' },
]);

const FIELD_LABELS = Object.freeze({
  'input.roof': 'тип крыши',
  'input.rise': 'высота кровли',
  'input.pitch': 'уклон кровли',
  'input.ridgeAt': 'положение конька',
  'input.gableForm': 'конструкция скатов',
  'input.order': 'ориентир композиции',
  'input.fold': 'излом скатов',
  'input.secondary': 'дополнительная отделка',
  'input.material': 'основной материал',
  'input.theme': 'палитра',
  'input.finish': 'отделка',
  'input.decor': 'детали фасада',
  'input.fixed': 'окна',
  'input.canopy': 'козырёк',
  'input.deck': 'терраса',
  'yard.garden': 'сад',
});

const REASON_REPLACEMENTS = [
  ['compat_decor', 'несовместимые детали фасада'],
  ['outlets', 'Меньше выпусков водостока'],
  ['applied', 'изменился состав деталей фасада'],
  ['checks', 'замечания по окнам'],
];

function formatFieldRu(field) {
  if (FIELD_LABELS[field]) return FIELD_LABELS[field];
  if (field.startsWith('input.')) return 'параметр дома';
  if (field.startsWith('yard.')) return 'параметр участка';
  return field;
}

function formatFieldsRu(fields) {
  const unique = [...new Set((fields || []).map(formatFieldRu))];
  return unique.length ? unique.join(', ') : 'без дополнительных полей';
}

function formatReasonRu(reason) {
  if (!reason) return 'ограничение проверки';
  const rawParts = String(reason)
    .split(/[;]+/)
    .map((p) => p.trim())
    .filter(Boolean);
  const translated = rawParts.map((part) => {
    let text = part;
    if (/outlets/i.test(text) || /меньше выпусков/i.test(text)) {
      text = 'Меньше выпусков водостока';
    } else {
      for (const [token, ru] of REASON_REPLACEMENTS) {
        text = text.replaceAll(token, ru);
      }
    }
    return text.replace(/[:;]/g, ' ').replace(/\s+/g, ' ').trim();
  });
  return [...new Set(translated.filter(Boolean))].join(', ');
}

function countWindowNotes(trial) {
  if (Number.isFinite(trial?.facts?.checksCount)) return Number(trial.facts.checksCount);
  const checks = trial?.signals?.checks;
  if (Array.isArray(checks)) return checks.reduce((acc, v) => acc + (Number(v) || 0), 0);
  return 0;
}

function summarizeJobNote(job) {
  const trials = job.trials || [];
  const direct = trials[0];
  let directText;
  if (direct && direct.ok && direct.met) {
    directText = 'Прямая попытка прошла.';
  } else if (job.target === 'wood' && direct && direct.ok && !direct.met) {
    directText = 'Прямая попытка не достигла цели. Покрытие не выделило зону входа.';
  } else {
    directText = `Прямая попытка не прошла (${formatReasonRu(direct?.reason)}).`;
  }

  if (job.winner === null || !job.project) {
    if (trials.length <= 1) {
      return `${directText} Исходный дом сохранён.`;
    }
    const last = trials[trials.length - 1];
    const lastReason = formatReasonRu(last?.reason);
    return `${directText} Последняя попытка тоже не прошла (${lastReason}). Исходный дом сохранён.`;
  }

  const win = trials[job.winner];
  const fieldsText = formatFieldsRu(win.changedFields);
  const notesCount = countWindowNotes(win);
  const notesText = notesCount > 0
    ? `Унаследованные замечания по окнам (${notesCount}) относятся к исходному дому.`
    : 'Унаследованных замечаний по окнам нет.';

  if (job.winner === 0) {
    return `${directText} Изменены ${fieldsText}. ${notesText}`;
  }
  const winLead = win.name === 'compound'
    ? 'Сработала составная вальма.'
    : win.name === 'wood_entry'
      ? 'Помогла привязка отделки ко входу.'
      : 'Сработала доработка.';
  return `${directText} ${winLead} Изменены ${fieldsText}. ${notesText}`;
}

function customizeCopiedUi(outDir, summary) {
  const htmlPath = path.join(outDir, 'index.html');
  let html = fs.readFileSync(htmlPath, 'utf8');
  html = html.replaceAll('Каталог возможностей GenFacade 3.7', 'Служебная проверка GenFacade 3.7');
  html = html.replaceAll(
    'Что можно изменить в доме',
    `Зависимые правки · ${summary.housesCount} домов`
  );
  html = html.replaceAll(
    'Одиночное действие из каталога 3.7, без агента и без оценки эстетики.',
    'Сначала проверяем просьбу напрямую. При неудаче меняем связанные детали и повторно проверяем дом. Исследовательские варианты. Проекты требуют архитектурной проверки.'
  );
  fs.writeFileSync(htmlPath, html, 'utf8');

  const appPath = path.join(outDir, 'app.mjs');
  let app = fs.readFileSync(appPath, 'utf8');
  app = app.replace(
    /function renderStats\(\) \{[\s\S]*?\n\}/,
    `function renderStats() {
  const s = data.summary;
  el('heroStats').innerHTML = \`
    <span class="pill">Сразу \${s.directOk}/\${s.totalJobs}</span>
    <span class="pill">С учётом доработок \${s.linkedOk}/\${s.totalJobs}</span>
    <span class="pill pill-muted">Домов \${s.housesCount}</span>
  \`;
}`
  );
  app = app.replace(
    'const houseId = pickHouseForAction(data, actionId, state.houseId);',
    'const houseId = state.houseId || pickHouseForAction(data, actionId);'
  );
  app = app.replaceAll(
    '${a.coverage}/${data.summary.housesCount}',
    '${a.coverage}/${a.coverage + a.refusedCount}'
  );
  app = app.replaceAll(
    'охват: ${action.coverage} из ${data.summary.housesCount} домов',
    'сработало на ${action.coverage} из ${action.coverage + action.refusedCount} домов'
  );
  app = app.replace(
    '    notice.hidden = true;',
    `    notice.hidden = !entry.note;
    notice.className = 'status-notice';
    notice.textContent = entry.note || '';`
  );
  app = app.replace(
    '    notice.textContent = `Отказ на ${house.id}: ${rText}. Справа показан исходный проект.`;',
    '    notice.textContent = entry.note || `На ${house.id} правка не применена (${rText}).`;'
  );
  fs.writeFileSync(appPath, app, 'utf8');
}

export function buildLinkedGallery(opts) {
  const { outDir, studioPath, linkedRows, projectsById } = opts;
  const targets = TARGET_META.map((t) => t.id);

  let totalJobs = 0;
  let directOk = 0;
  let linkedOk = 0;

  const winProjectMap = new Map();
  const noteMap = new Map();
  const houseRows = [];
  const coverage = new Map(targets.map((id) => [id, 0]));
  const refusedCount = new Map(targets.map((id) => [id, 0]));
  const reasonsByTarget = new Map(targets.map((id) => [id, {}]));

  for (const hRow of linkedRows) {
    const info = projectsById[hRow.id];
    if (!info?.project) throw new Error(`Missing base project for ${hRow.id}`);
    const baseRoof = info.project?.input?.roof;
    const jobsByTarget = new Map((hRow.jobs || []).map((j) => [j.target, j]));
    const rows = [];

    for (const meta of TARGET_META) {
      if (meta.id === baseRoof) {
        rows.push({
          id: meta.id,
          family: meta.family,
          ok: false,
          changed: false,
          reason: 'unchanged-input',
          signals: {},
        });
        continue;
      }
      const job = jobsByTarget.get(meta.id);
      if (!job) throw new Error(`Missing target ${meta.id} for house ${hRow.id}`);
      totalJobs += 1;
      const direct = job.trials?.[0];
      if (direct && direct.ok && direct.met) directOk += 1;
      const note = summarizeJobNote(job);
      noteMap.set(`${hRow.id}:${meta.id}`, note);

      if (job.winner !== null && job.project) {
        linkedOk += 1;
        coverage.set(meta.id, coverage.get(meta.id) + 1);
        winProjectMap.set(`${hRow.id}:${meta.id}`, job.project);
        const win = job.trials[job.winner];
        rows.push({
          id: meta.id,
          family: meta.family,
          ok: true,
          changed: true,
          reason: '',
          signals: win.signals || {},
        });
      } else {
        refusedCount.set(meta.id, refusedCount.get(meta.id) + 1);
        const r = formatReasonRu(direct?.reason || 'ограничение проверки');
        const rMap = reasonsByTarget.get(meta.id);
        rMap[r] = (rMap[r] || 0) + 1;
        rows.push({
          id: meta.id,
          family: meta.family,
          ok: false,
          changed: false,
          reason: note,
          signals: {},
        });
      }
    }

    houseRows.push({
      id: hRow.id,
      base: hRow.base,
      rows,
    });
  }

  const byFamily = {};
  for (const meta of TARGET_META) {
    if (!byFamily[meta.family]) byFamily[meta.family] = { family: meta.family, totalActions: 0, workingActions: 0 };
    byFamily[meta.family].totalActions += 1;
    if (coverage.get(meta.id) > 0) byFamily[meta.family].workingActions += 1;
  }

  const stats = {
    housesCount: linkedRows.length,
    actionsCount: TARGET_META.length,
    workingActionsCount: TARGET_META.filter((m) => coverage.get(m.id) > 0).length,
    actionsCoverageGe24: TARGET_META.filter((m) => coverage.get(m.id) >= 24).length,
    byFamily,
    actions: TARGET_META.map((m) => ({
      id: m.id,
      family: m.family,
      label: m.label,
      coverage: coverage.get(m.id),
      refusedCount: refusedCount.get(m.id),
      reasons: reasonsByTarget.get(m.id),
    })),
  };

  const baseLookup = new Map(Object.entries(projectsById).map(([hid, v]) => [JSON.stringify(v.project), hid]));
  const applyAction = (proj, act) => {
    const hid = baseLookup.get(JSON.stringify(proj));
    const win = hid ? winProjectMap.get(`${hid}:${act.id}`) : null;
    if (!win) throw new Error(`Missing winning project for ${hid}:${act.id}`);
    return structuredClone(win);
  };

  const built = buildGalleryData({
    outDir,
    studioPath,
    stats,
    houseRows,
    projectsById,
    actions: TARGET_META,
    applyAction,
  });

  const dataPath = path.join(outDir, 'data.json');
  const payload = JSON.parse(fs.readFileSync(dataPath, 'utf8'));
  const summaryLabel = `Сразу ${directOk}/${totalJobs} · С учётом доработок ${linkedOk}/${totalJobs}`;
  payload.summary = {
    ...payload.summary,
    totalJobs,
    directOk,
    linkedOk,
    label: summaryLabel,
  };
  for (const h of payload.houses) {
    for (const [tid, entry] of Object.entries(h.entries)) {
      const note = noteMap.get(`${h.id}:${tid}`);
      if (note) entry.note = note;
    }
  }
  const tmp = `${dataPath}.${process.pid}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(payload), 'utf8');
  fs.renameSync(tmp, dataPath);

  customizeCopiedUi(outDir, payload.summary);
  return { ...built, directOk, linkedOk, totalJobs, summaryLabel };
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

function runCli() {
  const args = parseCliArgs(process.argv.slice(2));
  const root = process.cwd();
  const rowsDir = path.resolve(root, args.rows || DEFAULT_ROWS);
  const housesDir = path.resolve(root, args.houses || DEFAULT_HOUSES);
  const outDir = path.resolve(root, args.out || DEFAULT_OUT);
  const studioPath = path.resolve(root, args.studio || DEFAULT_STUDIO);

  const files = fs.readdirSync(rowsDir).filter((f) => f.endsWith('.json')).sort();
  const linkedRows = files.map((f) => JSON.parse(fs.readFileSync(path.join(rowsDir, f), 'utf8')));
  const projectsById = {};
  for (const row of linkedRows) {
    const hDir = path.join(housesDir, row.id);
    const project = JSON.parse(fs.readFileSync(path.join(hDir, 'project.json'), 'utf8'));
    const cardPath = path.join(hDir, 'card.json');
    let title = row.id;
    if (fs.existsSync(cardPath)) {
      const c = JSON.parse(fs.readFileSync(cardPath, 'utf8'));
      title = c.label ? `${row.id} · ${c.label}` : row.id;
    }
    projectsById[row.id] = { project, title };
  }

  const report = buildLinkedGallery({ outDir, studioPath, linkedRows, projectsById });
  process.stdout.write(`GF8 linked gallery built: ${report.outDir} (${report.summaryLabel})\n`);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    runCli();
  } catch (err) {
    process.stderr.write(`${err?.stack ?? err}\n`);
    process.exit(1);
  }
}
