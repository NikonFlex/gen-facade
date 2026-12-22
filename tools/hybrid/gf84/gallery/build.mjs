import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { buildGallery as buildGf83Gallery } from '../../gf83/gallery/build.mjs';

const DEFAULT_OUT = 'outputs/gf84/web';
const DEFAULT_STUDIO = 'outputs/gf84/studio.html';

function mustReplace(src, target, replacement, fileLabel) {
  if (!src.includes(target)) {
    throw new Error(`GF8.4 patch failed in ${fileLabel}: target not found:\n${target}`);
  }
  return src.replace(target, replacement);
}

function patchSchema(src) {
  let out = src;
  out = mustReplace(
    out,
    `export const METHODS = Object.freeze([
  { id: 'strict', label: '1. Старый допуск', short: '1. Старый' },
  { id: 'flow', label: '2. + Водосток', short: '2. + Водосток' },
  { id: 'trim', label: '3. + Детали', short: '3. + Детали' },
  { id: 'color', label: '4. + Контраст', short: '4. + Контраст' },
]);`,
    `export const METHODS = Object.freeze([
  { id: 'prior', label: '1. GF8.3', short: '1. GF8.3' },
  { id: 'rise', label: '2. + Подъём', short: '2. + Подъём' },
  { id: 'vent', label: '3. + Вентиляция', short: '3. + Вентиляция' },
  { id: 'tint', label: '4. + Цвет входа', short: '4. + Цвет входа' },
]);`,
    'schema.mjs (METHODS)'
  );

  out = mustReplace(
    out,
    `export const AGENT_MODES = Object.freeze([
  { id: 'solo', label: 'Универсал' },
  { id: 'team', label: 'Команда (4 роли)' },
  { id: 'rules', label: 'Правила' },
]);`,
    `export const AGENT_MODES = Object.freeze([]);`,
    'schema.mjs (AGENT_MODES)'
  );

  out = mustReplace(
    out,
    `export const FILTERS = Object.freeze([
  { id: 'all', label: 'Все' },
  { id: 'flow_win', label: 'Выигрыш водостока' },
  { id: 'trim_win', label: 'Выигрыш деталей' },
  { id: 'color_win', label: 'Выигрыш контраста' },
  { id: 'has_exception', label: 'С исключением' },
  { id: 'has_agents', label: 'Агентная проба' },
]);`,
    `export const FILTERS = Object.freeze([
  { id: 'all', label: 'Все' },
  { id: 'rise_win', label: 'Выигрыш подъёма' },
  { id: 'vent_win', label: 'Выигрыш вентиляции' },
  { id: 'tint_win', label: 'Выигрыш цвета входа' },
  { id: 'has_exception', label: 'С исключением' },
]);`,
    'schema.mjs (FILTERS)'
  );

  out = mustReplace(
    out,
    `export const EXCEPTION_LABELS = Object.freeze({
  none: 'Без исключений (стандартный допуск)',
  flow: 'Экспериментальное исключение по водостоку (проверен путь воды к нижней кромке)',
  trim: 'Экспериментальное исключение по фронтонным деталям 110/112 при исчезновении фронтона',
  both: 'Оба экспериментальных исключения (водосток и фронтонные детали 110/112)',
});`,
    `export const EXCEPTION_LABELS = Object.freeze({
  none: 'Без исключений (стандартный допуск)',
  flow: 'Экспериментальное исключение по водостоку (проверен путь воды к нижней кромке)',
  trim: 'Экспериментальное исключение по фронтонным деталям 110/112 при исчезновении фронтона',
  both: 'Оба экспериментальных исключения (водосток и фронтонные детали 110/112)',
  vent: 'Экспериментальная замена парапета с проверкой каждого вентиляционного выхода',
});`,
    'schema.mjs (EXCEPTION_LABELS)'
  );

  out = mustReplace(
    out,
    `export const AGENTS_NOTE_RU =
  'Одна локальная Qwen решает задачу в двух режимах. На каждом из трёх знакомых домов у каждого режима четыре попытки. Модель читает текстовые ответы движка. Изображения ей не передаём.';`,
    `export const AGENTS_NOTE_RU = '';`,
    'schema.mjs (AGENTS_NOTE_RU)'
  );

  out = mustReplace(
    out,
    `  'yard.garden': 'стиль сада',
});`,
    `  'yard.garden': 'стиль сада',
  'input.gf84Vent': 'вентиляция (GF8.4)',
  'input.gf84Tint': 'цвет входа (GF8.4)',
});`,
    'schema.mjs (FIELD_LABELS)'
  );

  out = mustReplace(
    out,
    `  if (!raw.summary || !raw.summary.strict || !raw.summary.flow) {
    throw new Error('invalid_schema: summary must contain strict, flow, trim, color');
  }`,
    `  if (!raw.summary || !raw.summary.prior || !raw.summary.vent) {
    throw new Error('invalid_schema: summary must contain prior, rise, vent, tint');
  }`,
    'schema.mjs (validateData)'
  );

  return out;
}

function patchState(src) {
  let out = src;
  out = mustReplace(
    out,
    `    mode: 'flow',`,
    `    mode: 'vent',`,
    'state.mjs (initial mode)'
  );

  out = mustReplace(
    out,
    `export function hasAgents(house) {
  if (!house?.agents || typeof house.agents !== 'object') return false;
  return ['solo', 'team', 'rules'].some((k) => Array.isArray(house.agents[k]) && house.agents[k].length > 0);
}`,
    `export function hasAgents() {
  return false;
}`,
    'state.mjs (hasAgents)'
  );

  out = mustReplace(
    out,
    `export function isAgentMode(mode) {
  return mode === 'solo' || mode === 'team' || mode === 'rules';
}`,
    `export function isAgentMode() {
  return false;
}`,
    'state.mjs (isAgentMode)'
  );

  out = mustReplace(
    out,
    `    if (filter === 'flow_win') return beatsPick(h, 'flow', 'strict');
    if (filter === 'trim_win') return beatsPick(h, 'trim', 'flow');
    if (filter === 'color_win') return beatsPick(h, 'color', 'trim');
    if (filter === 'has_exception') return (h.trials || []).some((t) => t.ok && t.exception && t.exception !== 'none');
    if (filter === 'has_agents') return hasAgents(h);`,
    `    if (filter === 'rise_win') return beatsPick(h, 'rise', 'prior');
    if (filter === 'vent_win') return beatsPick(h, 'vent', 'rise');
    if (filter === 'tint_win') return beatsPick(h, 'tint', 'vent');
    if (filter === 'has_exception') return (h.trials || []).some((t) => t.ok && t.exception && t.exception !== 'none');`,
    'state.mjs (filterHouses)'
  );

  out = mustReplace(
    out,
    `export function pickDefaultSelection(data) {
  const houses = data?.houses || [];
  const flowWin = houses.find((h) => beatsPick(h, 'flow', 'strict'));
  if (flowWin) return { houseId: flowWin.id, mode: 'flow' };
  const first = houses[0];
  return { houseId: first?.id || null, mode: 'flow' };
}`,
    `export function pickDefaultSelection(data) {
  const houses = data?.houses || [];
  const ventWin = houses.find((h) => beatsPick(h, 'vent', 'prior'));
  if (ventWin) return { houseId: ventWin.id, mode: 'vent' };
  const first = houses[0];
  return { houseId: first?.id || null, mode: 'vent' };
}`,
    'state.mjs (pickDefaultSelection)'
  );

  out = mustReplace(
    out,
    `  const rawMode = parts[1] ? decodeURIComponent(parts[1]) : 'flow';
  const mode = ALL_MODE_IDS.has(rawMode) ? rawMode : 'flow';`,
    `  const rawMode = parts[1] ? decodeURIComponent(parts[1]) : 'vent';
  const mode = ALL_MODE_IDS.has(rawMode) ? rawMode : 'vent';`,
    'state.mjs (parseHash)'
  );

  return out;
}

function patchIndexHtml(src) {
  let out = src;
  out = mustReplace(
    out,
    `<title>GF8.3 · Новая скатная крыша и дерево у входа</title>`,
    `<title>GF8.4 · Новая скатная крыша и дерево у входа</title>`,
    'index.html (title)'
  );

  out = mustReplace(
    out,
    `<div class="eyebrow">GenFacade 3.7 · Исследовательский контроль GF8.3</div>`,
    `<div class="eyebrow">Студия 3.7 · опыт GF8.4 · изолированный эксперимент</div>`,
    'index.html (eyebrow)'
  );

  out = mustReplace(
    out,
    `        <div class="rail-hint">Дома с агентами — фильтр «Агентная проба».</div>\n`,
    '',
    'index.html (rail-hint)'
  );

  out = mustReplace(
    out,
    `<h3>Исходник</h3>`,
    `<h3>Исходный дом</h3>`,
    'index.html (before header)'
  );

  out = mustReplace(
    out,
    `id="beforeStudio" class="studio-btn" href="#" target="_blank" rel="noopener">Открыть в Студии 3.7 ↗</a>`,
    `id="beforeStudio" class="studio-btn" href="#" target="_blank" rel="noopener">Студия 3.7 · опыт GF8.4 ↗</a>`,
    'index.html (beforeStudio)'
  );

  out = mustReplace(
    out,
    `id="afterStudio" class="studio-btn" href="#" target="_blank" rel="noopener">Открыть в Студии 3.7 ↗</a>`,
    `id="afterStudio" class="studio-btn" href="#" target="_blank" rel="noopener">Студия 3.7 · опыт GF8.4 ↗</a>`,
    'index.html (afterStudio)'
  );

  out = mustReplace(
    out,
    `        <section id="agentsPanel" class="panel" hidden>
          <div class="panel-head">
            <div>
              <h3>Агентная проба</h3>
              <p id="agentsNote" class="panel-sub"></p>
            </div>
            <div id="agentTabs" class="seg-group"></div>
          </div>
          <div id="agentSteps" class="agent-steps"></div>
        </section>`,
    `        <section id="agentsPanel" class="panel" hidden></section>`,
    'index.html (agentsPanel)'
  );

  return out;
}

function patchApp(src) {
  let out = src;
  out = mustReplace(
    out,
    `const EXC_SHORT = {
  none: '—',
  flow: 'водосток',
  trim: 'детали',
  both: 'оба',
};`,
    `const EXC_SHORT = {
  none: '—',
  flow: 'водосток',
  trim: 'детали',
  both: 'оба',
  vent: 'вентиляция',
};`,
    'app.mjs (EXC_SHORT)'
  );

  out = mustReplace(
    out,
    `const beats = state.mode !== 'strict' && beatsPick(h, state.mode, 'strict');`,
    `const beats = state.mode !== 'prior' && beatsPick(h, state.mode, 'prior');`,
    'app.mjs (beatsPick prior)'
  );

  out = mustReplace(
    out,
    `function renderAgents(house, shownTrialIdx) {
  const panel = el('agentsPanel');
  if (!hasAgents(house)) {
    panel.hidden = true;
    return;
  }`,
    `function renderAgents() {
  const panel = el('agentsPanel');
  if (panel) panel.hidden = true;
  return;`,
    'app.mjs (disable renderAgents)'
  );

  return out;
}

export function buildGallery(options = {}) {
  const root = process.cwd();
  const outDir = path.resolve(root, options.out || DEFAULT_OUT);
  const studioPath = path.resolve(root, options.studio || DEFAULT_STUDIO);

  buildGf83Gallery({ out: outDir, studio: studioPath });

  const patches = [
    ['schema.mjs', patchSchema],
    ['state.mjs', patchState],
    ['index.html', patchIndexHtml],
    ['app.mjs', patchApp],
  ];

  for (const [name, fn] of patches) {
    const filePath = path.join(outDir, name);
    const updated = fn(fs.readFileSync(filePath, 'utf8'));
    fs.writeFileSync(filePath, updated, 'utf8');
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
  const report = buildGallery(parseArgs(process.argv.slice(2)));
  process.stdout.write(`GF8.4 gallery built: ${report.outDir} (data.json untouched)\n`);
}
