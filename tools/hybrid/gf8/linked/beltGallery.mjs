import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { applyPatch, computePatch } from '../gallery/patch.mjs';

const DEFAULT_WEB_DIR = 'outputs/gf8-linked/web';
const DEFAULT_BELT_DIR = 'outputs/gf8-linked/belt';
const BELT_ID = 'belt';
const BELT_FAMILY = 'secondary';
const BELT_LABEL = 'Дерево с сохранением пояса';
const BELT_LOST_NOTE = 'Исчезла прежняя отделка первого этажа. См. вариант с сохранением пояса.';
const CRITIC_WEAK_NOTE = 'По оценке критика акцент с улицы слабо заметен.';
const CRITIC_BUNDLE_NOTE = 'В одиночной пробе с деревом критик слабо различал акцент с улицы.';
const DRAIN_CHECK_NOTE = 'Нужна проверка водоотвода до выдачи проекта.';
const NA_NOTE = 'У дома не было пояса на первом этаже. Дополнительная проверка не нужна.';
const HEADER_NOTE = 'Последняя карточка проверяется только на домах с поясом на первом этаже.';
const WEAK_CRITIC_HOUSES = new Set(['h21', 'h24']);

function writeAtomic(filePath, content) {
  const tmp = `${filePath}.${process.pid}.tmp`;
  fs.writeFileSync(tmp, content, 'utf8');
  fs.renameSync(tmp, filePath);
}

function appendUniqueNote(entry, extra) {
  if (!entry || !extra) return;
  const cur = String(entry.note || '').trim();
  if (cur.includes(extra)) return;
  entry.note = cur ? `${cur} ${extra}` : extra;
}

function fmtArea(val) {
  return Number.isFinite(Number(val)) ? Number(val).toFixed(1) : '—';
}

function buildBeltNote(bRow) {
  const baseA = fmtArea(bRow.baseBeltArea);
  const keptA = fmtArea(bRow.keptBeltArea);
  const woodA = fmtArea(bRow.woodArea);
  if (bRow.ok && bRow.project) {
    return `Пояс сохранён (${keptA} из ${baseA} м²), деревянная вставка у входа ${woodA} м².`;
  }
  const why = bRow.reason ? ` (${bRow.reason})` : '';
  return `Вариант с сохранением пояса не прошёл${why}. Выполнен откат к исходному дому (пояс исходно ${baseA} м²).`;
}

function patchUiFiles(webDir) {
  const htmlPath = path.join(webDir, 'index.html');
  if (fs.existsSync(htmlPath)) {
    const html = fs.readFileSync(htmlPath, 'utf8');
    if (!html.includes(HEADER_NOTE)) {
      const updated = html.replace(
        /<p class="task-line">([\s\S]*?)<\/p>/,
        `<p class="task-line">$1 ${HEADER_NOTE}</p>`
      );
      if (updated !== html) writeAtomic(htmlPath, updated);
    }
  }

  const appPath = path.join(webDir, 'app.mjs');
  if (fs.existsSync(appPath)) {
    let app = fs.readFileSync(appPath, 'utf8');
    if (!app.includes('entry.beltNotApplicable')) {
      app = app.replace(
        '} else if (isSameOptionReason(entry.reason)) {',
        `} else if (entry.beltNotApplicable) {
    badge.className = 'badge badge-tie';
    badge.textContent = 'Без пояса';
    afterBadge.className = 'badge badge-tie';
    afterBadge.textContent = 'Исходник';
    afterCard.className = 'vp-card';
    notice.hidden = false;
    notice.className = 'status-notice';
    notice.textContent = entry.note || '';
  } else if (isSameOptionReason(entry.reason)) {`
      );
      writeAtomic(appPath, app);
    }
  }
}

export function addBeltCard({ webDir, beltDir }) {
  const dataPath = path.join(webDir, 'data.json');
  if (!fs.existsSync(dataPath)) {
    throw new Error(`Missing web data.json: ${dataPath}`);
  }
  const data = JSON.parse(fs.readFileSync(dataPath, 'utf8'));

  let applicableCount = 0;
  let beltOk = 0;
  let beltFail = 0;
  const reasons = {};

  for (const house of data.houses) {
    const isBaseFinish = house.base?.project?.input?.finish === 'base';

    // Always append honest caveats on wood / bundle entries
    const woodEntry = house.entries?.wood;
    const bundleEntry = house.entries?.bundle;
    if (isBaseFinish && woodEntry?.ok && woodEntry?.changed) {
      appendUniqueNote(woodEntry, BELT_LOST_NOTE);
    }
    if (
      isBaseFinish &&
      bundleEntry?.ok &&
      bundleEntry?.changed &&
      (bundleEntry.bundleStatus === 'full' || bundleEntry.patch?.input?.set?.secondary === 'wood')
    ) {
      appendUniqueNote(bundleEntry, BELT_LOST_NOTE);
    }
    if (WEAK_CRITIC_HOUSES.has(house.id)) {
      if (woodEntry) appendUniqueNote(woodEntry, CRITIC_WEAK_NOTE);
      if (bundleEntry?.changed && bundleEntry.patch?.input?.set?.secondary === 'wood') {
        appendUniqueNote(bundleEntry, CRITIC_BUNDLE_NOTE);
      }
    }
    if (bundleEntry?.bundleMetrics?.covered === false) {
      appendUniqueNote(bundleEntry, DRAIN_CHECK_NOTE);
    }

    if (!isBaseFinish) {
      house.entries[BELT_ID] = {
        ok: false,
        changed: false,
        beltNotApplicable: true,
        reason: 'unchanged-input',
        note: NA_NOTE,
      };
      continue;
    }

    applicableCount += 1;
    const bPath = path.join(beltDir, `${house.id}.json`);
    if (!fs.existsSync(bPath)) {
      throw new Error(`Missing belt file for ${house.id}: ${bPath}`);
    }
    const bRow = JSON.parse(fs.readFileSync(bPath, 'utf8'));
    if (bRow.id !== house.id) {
      throw new Error(`Belt id mismatch in ${bPath}: got ${bRow.id}`);
    }

    const note = buildBeltNote(bRow);
    if (!bRow.ok || !bRow.project) {
      beltFail += 1;
      const failKey = bRow.reason || 'откат к исходнику';
      reasons[failKey] = (reasons[failKey] || 0) + 1;
      house.entries[BELT_ID] = {
        ok: false,
        changed: false,
        reason: note,
        note,
      };
      continue;
    }

    beltOk += 1;
    const patch = computePatch(house.base.project, bRow.project);
    const restored = applyPatch(house.base.project, patch);
    if (
      JSON.stringify(restored.input) !== JSON.stringify(bRow.project.input) ||
      JSON.stringify(restored.yard) !== JSON.stringify(bRow.project.yard)
    ) {
      throw new Error(`Belt patch round-trip mismatch for ${house.id}`);
    }
    house.entries[BELT_ID] = {
      ok: true,
      changed: true,
      reason: '',
      note,
      patch,
      signals: bRow.signals || {},
    };
  }

  const actionEntry = {
    id: BELT_ID,
    family: BELT_FAMILY,
    label: BELT_LABEL,
    coverage: beltOk,
    refusedCount: beltFail,
    reasons,
  };
  const existingIdx = data.actions.findIndex((a) => a.id === BELT_ID);
  if (existingIdx >= 0) data.actions[existingIdx] = actionEntry;
  else data.actions.push(actionEntry);

  data.summary = {
    ...data.summary,
    beltApplicable: applicableCount,
    beltOk,
    beltFail,
    actionsCount: data.actions.length,
  };

  writeAtomic(dataPath, JSON.stringify(data));
  patchUiFiles(webDir);
  return { applicableCount, beltOk, beltFail };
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
  const beltDir = path.resolve(process.cwd(), args.belt || DEFAULT_BELT_DIR);
  const res = addBeltCard({ webDir, beltDir });
  process.stdout.write(
    `GF8 belt card added: ${res.beltOk}/${res.applicableCount} (fail=${res.beltFail})\n`
  );
}
