import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { rank } from './menu.mjs';

const DEFAULT_ROOT = 'outputs/gf822';
const EXPECTED_COUNT = 48;
const SCORE_KEYS = ['s', 'a', 'width', 'shutters', 'finish'];
const METHODS = ['base', 'first', 'solo', 'best'];

const REASON_RU = Object.freeze({
  light: 'падение освещённости сверх допуска',
  pier: 'недостаточная ширина простенка',
  overlap: 'пересечение окон или ставней',
  collision: 'столкновение элементов фасада',
  geometry: 'нарушение геометрии проёма',
  axes: 'нарушение осей фасада',
  bounds: 'выход элемента за границы стены',
  outlets: 'снижение числа выпусков водостока',
  applied: 'пропали детали фасада',
  drain: 'нарушение водоотвода',
  privacy: 'рост просматриваемости спален',
  view: 'нарушение обзора',
  shutters: 'ставни не помещаются у проёма',
  width: 'окно не удалось расширить',
  finish: 'неприменимая отделка фасада',
});

function cleanPunct(text) {
  return String(text ?? '')
    .replaceAll(':', ' — ')
    .replaceAll(';', ',')
    .replace(/\s+/g, ' ')
    .trim();
}

function formatReasonRu(reason) {
  const raw = String(reason ?? '').trim();
  if (!raw) return 'неизвестная причина';
  const parts = raw
    .split(/[;,+]+/)
    .map((s) => s.trim())
    .filter(Boolean);
  return cleanPunct(parts.map((p) => REASON_RU[p.toLowerCase()] || p).join(', '));
}

function writeJsonAtomic(filePath, value) {
  const tmp = `${filePath}.${process.pid}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(value, null, 2) + '\n', 'utf8');
  fs.renameSync(tmp, filePath);
}

function assertRange0100(val, label) {
  assert(
    typeof val === 'number' && Number.isFinite(val) && val >= 0 && val <= 100,
    `Оценка ${label} вне диапазона 0..100: ${val}`
  );
}

function validateRow(row, id, idx) {
  assert(row && typeof row === 'object', `${id}: строка #${idx} не объект`);
  assert(typeof row.ok === 'boolean', `${id}: строка #${idx} без булева ok`);
  if (row.ok) {
    for (const key of SCORE_KEYS) assertRange0100(row[key], `${id}[${idx}].${key}`);
    assert(typeof row.loss === 'number' && Number.isFinite(row.loss), `${id}[${idx}]: некорректная loss`);
    assert(Number.isInteger(row.edits) && row.edits >= 0, `${id}[${idx}]: некорректное edits`);
    assert(typeof row.label === 'string', `${id}[${idx}]: нет label`);
  } else {
    assert(typeof row.reason === 'string' && row.reason.trim().length > 0, `${id}[${idx}]: нет reason в отказе`);
    assert(row.option && typeof row.option === 'object', `${id}[${idx}]: нет option в отказе`);
  }
}

function comparePair(a, b) {
  const ab = rank([a, b]);
  const ba = rank([b, a]);
  if (ab === 0 && ba === 1) return 1;
  if (ab === 1 && ba === 0) return -1;
  return 0;
}

function uniqueReasons(rows) {
  const out = [];
  const seen = new Set();
  for (const r of rows) {
    const text = formatReasonRu(r.reason);
    if (text && !seen.has(text)) {
      seen.add(text);
      out.push(text);
    }
  }
  return out;
}

export function buildIssues(rows, picks, attempts) {
  const issues = [];
  const baseRow = rows[picks.base];

  for (const [key, title] of [
    ['first', 'Первая попытка'],
    ['solo', 'Независимая сборка'],
  ]) {
    const attIdx = attempts[key];
    const attRow = rows[attIdx];
    if (!attRow.ok) {
      issues.push(
        cleanPunct(`${title} отклонена (${formatReasonRu(attRow.reason)}), выполнен откат к исходному дому.`)
      );
    } else if (comparePair(attRow, baseRow) < 0) {
      issues.push(cleanPunct(`${title} уступила исходному дому по рангу, выполнен откат к исходному дому.`));
    }
  }

  const bestRow = rows[picks.best];
  const b = bestRow.option || {};

  if (bestRow.width < 100) {
    const cands = rows.filter((r) => {
      const o = r.option;
      return (
        o &&
        o.cm === 10 &&
        (o.group === false || o.group === true) &&
        o.theme === b.theme &&
        o.code === b.code &&
        o.scale === b.scale &&
        o.fold === b.fold
      );
    });
    const ok = cands.filter((r) => r.ok);
    const fail = cands.filter((r) => !r.ok);
    if (ok.some((r) => r.width > bestRow.width)) {
      issues.push('Расширение окон на 10 см допустимо, но уступило итоговому варианту по общему рангу.');
    } else if (fail.length > 0) {
      issues.push(cleanPunct(`Расширение окон на 10 см не прошло — ${uniqueReasons(fail).join(', ')}.`));
    } else if (ok.length > 0) {
      issues.push('Расширение окон на 10 см не дало полного прироста по всем окнам гостиных.');
    }
  }

  if (bestRow.shutters < 100) {
    const cands = rows.filter((r) => {
      const o = r.option;
      return o && o.code > 0 && o.cm === b.cm && o.group === b.group && o.theme === b.theme;
    });
    const ok = cands.filter((r) => r.ok);
    const fail = cands.filter((r) => !r.ok);
    if (ok.some((r) => r.shutters > bestRow.shutters)) {
      issues.push('Более полное оформление ставнями допустимо, но уступило итоговому варианту по общему рангу.');
    } else if (fail.length > 0) {
      issues.push(cleanPunct(`Установка ставней не прошла — ${uniqueReasons(fail).join(', ')}.`));
    } else if (ok.length > 0) {
      issues.push('Ставни удалось установить только на часть окон стены входа.');
    }
  }

  if (bestRow.finish < 100) {
    const cands = rows.filter((r) => {
      const o = r.option;
      return (
        o &&
        (o.theme === 3 || o.theme === 4) &&
        o.cm === b.cm &&
        o.group === b.group &&
        o.code === b.code &&
        o.scale === b.scale &&
        o.fold === b.fold
      );
    });
    const ok = cands.filter((r) => r.ok);
    const fail = cands.filter((r) => !r.ok);
    if (ok.some((r) => r.finish > bestRow.finish)) {
      issues.push('Отделка штукатуркой допустима, но уступила итоговому варианту по общему рангу.');
    } else {
      const finishNotes = [];
      const seenNotes = new Set();
      for (const r of [bestRow, ...ok]) {
        if (r.ok && r.finish < 100 && typeof r.finishIssue === 'string' && r.finishIssue.trim()) {
          for (const note of cleanPunct(r.finishIssue).split('. ')) {
            if (!seenNotes.has(note)) {
              seenNotes.add(note);
              finishNotes.push(note);
            }
          }
        }
      }
      if (finishNotes.length > 0) {
        issues.push(cleanPunct(`Отделка штукатуркой не набрала 100% — ${finishNotes.join(', ')}.`));
      } else if (fail.length > 0) {
        issues.push(cleanPunct(`Отделка штукатуркой не прошла — ${uniqueReasons(fail).join(', ')}.`));
      }
    }
  }

  return issues.map(cleanPunct);
}

function toVariant(row, image) {
  return {
    image,
    s: row.s,
    a: row.a,
    loss: row.loss,
    width: row.width,
    shutters: row.shutters,
    finish: row.finish,
    label: row.label,
  };
}

export function buildReport(options = {}) {
  const root = path.resolve(process.cwd(), options.root || DEFAULT_ROOT);
  const rowsDir = path.join(root, 'rows');
  const eyesDir = path.join(root, 'eyes');
  const visionPath = path.join(root, 'vision.json');

  assert(fs.existsSync(rowsDir), `Не найден каталог rows: ${rowsDir}`);
  assert(fs.existsSync(eyesDir), `Не найден каталог eyes: ${eyesDir}`);
  assert(fs.existsSync(visionPath), `Не найден файл vision.json: ${visionPath}`);

  const rowFiles = fs
    .readdirSync(rowsDir)
    .filter((f) => f.endsWith('.json'))
    .sort();
  assert.equal(rowFiles.length, EXPECTED_COUNT, `Ожидается ровно ${EXPECTED_COUNT} домов, найдено ${rowFiles.length}`);

  const visionDoc = JSON.parse(fs.readFileSync(visionPath, 'utf8'));
  assert(Array.isArray(visionDoc.rows), 'vision.json: отсутствует массив rows');

  const visionByHouse = new Map();
  for (const v of visionDoc.rows) {
    assert(typeof v.id === 'string' && v.id.length > 0, 'vision.json: пустой id');
    assert(Number.isInteger(v.opening) && v.opening >= 0, `vision.json: некорректный opening у ${v.id}`);
    if (!visionByHouse.has(v.id)) visionByHouse.set(v.id, []);
    visionByHouse.get(v.id).push({
      opening: v.opening,
      kind: v.kind,
      isolated: v.isolated,
      direct: v.direct,
    });
  }

  const seenIds = new Set();
  const methodRows = Object.fromEntries(METHODS.map((m) => [m, []]));
  const refusalByReason = {};
  let refusalTotal = 0;
  const rollbacks = { first: 0, solo: 0 };
  const cases = [];

  for (const file of rowFiles) {
    const stem = file.replace(/\.json$/, '');
    const doc = JSON.parse(fs.readFileSync(path.join(rowsDir, file), 'utf8'));
    assert.equal(doc.id, stem, `Несовпадение id (${doc.id}) и имени файла (${stem})`);
    assert(!seenIds.has(doc.id), `Повторный дом: ${doc.id}`);
    seenIds.add(doc.id);

    assert(Array.isArray(doc.rows) && doc.rows.length > 0, `${doc.id}: пустой rows`);
    doc.rows.forEach((r, idx) => validateRow(r, doc.id, idx));

    for (const r of doc.rows) {
      if (!r.ok) {
        refusalTotal += 1;
        const key = r.reason.trim();
        refusalByReason[key] = (refusalByReason[key] || 0) + 1;
      }
    }

    assert(doc.picks && typeof doc.picks === 'object', `${doc.id}: нет picks`);
    assert(doc.attempts && typeof doc.attempts === 'object', `${doc.id}: нет attempts`);

    for (const m of METHODS) {
      const idx = doc.picks[m];
      assert(Number.isInteger(idx) && idx >= 0 && idx < doc.rows.length, `${doc.id}: неверный индекс picks.${m}`);
      assert(doc.rows[idx].ok === true, `${doc.id}: picks.${m} указывает на отказ`);
    }

    const expectedBest = rank(doc.rows);
    assert.equal(doc.picks.best, expectedBest, `${doc.id}: picks.best (${doc.picks.best}) != rank(rows) (${expectedBest})`);

    const baseRow = doc.rows[doc.picks.base];
    for (const m of ['first', 'solo']) {
      const attIdx = doc.attempts[m];
      assert(Number.isInteger(attIdx) && attIdx >= 0 && attIdx < doc.rows.length, `${doc.id}: неверный индекс attempts.${m}`);
      const attRow = doc.rows[attIdx];
      const mustRollback = !attRow.ok || comparePair(attRow, baseRow) < 0;
      if (mustRollback) {
        assert.equal(
          doc.picks[m],
          doc.picks.base,
          `${doc.id}: для ${m} ожидался откат к base (${doc.picks.base}), получено ${doc.picks[m]}`
        );
        rollbacks[m] += 1;
      } else if (comparePair(attRow, baseRow) > 0) {
        assert.equal(
          doc.picks[m],
          attIdx,
          `${doc.id}: для ${m} попытка лучше базы, но выбран ${doc.picks[m]} вместо ${attIdx}`
        );
      }
    }

    for (const m of METHODS) methodRows[m].push(doc.rows[doc.picks[m]]);

    const eyesPath = path.join(eyesDir, `${doc.id}.json`);
    assert(fs.existsSync(eyesPath), `${doc.id}: отсутствует файл ${eyesPath}`);
    const eyesDoc = JSON.parse(fs.readFileSync(eyesPath, 'utf8'));
    assert.equal(eyesDoc.id, doc.id, `${doc.id}: несовпадение id в eyes`);
    assert(eyesDoc.images && typeof eyesDoc.images === 'object', `${doc.id}: нет images в eyes`);
    for (const imgKey of ['source', 'first', 'actual']) {
      assert(
        typeof eyesDoc.images[imgKey] === 'string' && eyesDoc.images[imgKey].length > 0,
        `${doc.id}: пустое изображение eyes.images.${imgKey}`
      );
    }
    assert(Array.isArray(eyesDoc.samples), `${doc.id}: нет массива samples в eyes`);

    const sampleOpenings = eyesDoc.samples.map((s) => s.opening).sort((a, b) => a - b);
    const houseVision = (visionByHouse.get(doc.id) || []).sort((a, b) => a.opening - b.opening);
    const visionOpenings = houseVision.map((v) => v.opening);
    assert.deepEqual(
      visionOpenings,
      sampleOpenings,
      `${doc.id}: несовпадение opening в vision (${visionOpenings}) и eyes.samples (${sampleOpenings})`
    );

    cases.push({
      id: doc.id,
      base: toVariant(doc.rows[doc.picks.base], eyesDoc.images.source),
      first: toVariant(doc.rows[doc.picks.first], eyesDoc.images.first),
      best: toVariant(doc.rows[doc.picks.best], eyesDoc.images.actual),
      issues: buildIssues(doc.rows, doc.picks, doc.attempts),
      vision: houseVision,
    });
  }

  for (const vid of visionByHouse.keys()) {
    assert(seenIds.has(vid), `vision.json содержит неизвестный дом: ${vid}`);
  }

  const summarize = (list) => {
    const mean = (k) => list.reduce((sum, r) => sum + r[k], 0) / list.length;
    return {
      full: list.filter((r) => r.s === 100).length,
      s: mean('s'),
      a: mean('a'),
      width: mean('width'),
      shutters: mean('shutters'),
      finish: mean('finish'),
      maxLoss: Math.max(...list.map((r) => r.loss)),
    };
  };

  const compareLists = (aList, bList) => {
    let better = 0;
    let equal = 0;
    let worse = 0;
    let sumDeltaS = 0;
    let sumDeltaA = 0;
    for (let i = 0; i < aList.length; i++) {
      const c = comparePair(aList[i], bList[i]);
      if (c > 0) better += 1;
      else if (c < 0) worse += 1;
      else equal += 1;
      sumDeltaS += aList[i].s - bList[i].s;
      sumDeltaA += aList[i].a - bList[i].a;
    }
    return {
      better,
      equal,
      worse,
      meanDeltaS: sumDeltaS / aList.length,
      meanDeltaA: sumDeltaA / aList.length,
    };
  };

  const results = {
    count: EXPECTED_COUNT,
    methods: Object.fromEntries(METHODS.map((m) => [m, summarize(methodRows[m])])),
    comparisons: {
      bestVsSolo: compareLists(methodRows.best, methodRows.solo),
      bestVsFirst: compareLists(methodRows.best, methodRows.first),
    },
    refusals: {
      total: refusalTotal,
      byReason: refusalByReason,
    },
    rollbacks,
  };

  const gallery = { cases };
  writeJsonAtomic(path.join(root, 'results.json'), results);
  writeJsonAtomic(path.join(root, 'gallery.json'), gallery);
  return { results, gallery };
}

function parseArgs(argv) {
  const opts = {};
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--root' && i + 1 < argv.length) opts.root = argv[++i];
  }
  return opts;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const { results } = buildReport(parseArgs(process.argv.slice(2)));
  process.stdout.write(
    `GF8.22 report ok: ${results.count} houses, best full ${results.methods.best.full}/${results.count}\n`
  );
}
