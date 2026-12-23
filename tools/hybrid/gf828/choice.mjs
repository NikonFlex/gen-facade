const EPS = 1e-6;

function fail(msg) {
 throw new Error(msg);
}

function assertFinite(value, label) {
 if (typeof value !== 'number' || !Number.isFinite(value)) {
  fail(`Неконечное число ${label}`);
 }
}

function validateChanges(changes, label) {
 if (!Array.isArray(changes) || !changes.length) {
  fail(`Некорректный список changes: ${label}`);
 }
 for (const pair of changes) {
  if (
   !Array.isArray(pair) ||
   pair.length !== 2 ||
   !Number.isInteger(pair[0]) ||
   pair[0] < 0 ||
   !Number.isInteger(pair[1]) ||
   pair[1] < 0
  ) {
   fail(`Некорректная пара в changes: ${label}`);
  }
 }
}

function validateOkRow(row, base, idx) {
 const label = `row[${idx}]`;
 if (row.reason !== '') fail(`У допустимой строки ${label} должна быть пустая причина`);
 assertFinite(row.cm, `${label}.cm`);
 if (row.cm !== 5 && row.cm !== 10) fail(`Недопустимое значение ${label}.cm=${row.cm}`);
 if (!Number.isInteger(row.extra) || row.extra < 0) fail(`Некорректное значение ${label}.extra`);
 assertFinite(row.a, `${label}.a`);
 assertFinite(row.rays, `${label}.rays`);
 assertFinite(row.loss, `${label}.loss`);
 assertFinite(row.shadow, `${label}.shadow`);
 assertFinite(row.third, `${label}.third`);
 if (typeof row.hash !== 'string' || !row.hash.trim()) fail(`Отсутствует ${label}.hash`);
 validateChanges(row.changes, label);
 if (row.a < base.a - EPS) fail(`${label}.a меньше base.a`);
 if (row.rays > base.rays + EPS) fail(`${label}.rays больше base.rays`);
 if (row.loss > EPS) fail(`${label}.loss превышает 1e-6`);
 if (row.shadow > EPS) fail(`${label}.shadow превышает 1e-6`);
 if (row.third > EPS) fail(`${label}.third превышает 1e-6`);
}

function pickBest(candidates, mode) {
 let best = candidates[0];
 for (let k = 1; k < candidates.length; k++) {
  const cur = candidates[k];
  const r = cur.row;
  const b = best.row;
  if (r.cm !== b.cm) {
   if (r.cm > b.cm) best = cur;
   continue;
  }
  if (mode === 'minimal') {
   if (r.extra !== b.extra) {
    if (r.extra < b.extra) best = cur;
   } else if (r.a > b.a + EPS) {
    best = cur;
   }
  } else {
   if (r.a > b.a + EPS) {
    best = cur;
   } else if (Math.abs(r.a - b.a) <= EPS && r.extra < b.extra) {
    best = cur;
   }
  }
 }
 return best.idx;
}

export function choose(doc) {
 if (!doc || typeof doc !== 'object') fail('Ожидается объект документа');
 const {base, rows} = doc;
 if (!base || typeof base !== 'object') fail('Отсутствует base');
 assertFinite(base.a, 'base.a');
 assertFinite(base.rays, 'base.rays');
 if (typeof base.hash !== 'string' || !base.hash.trim()) fail('Отсутствует base.hash');
 if (!Array.isArray(rows)) fail('Отсутствует массив rows');

 const candidates = [];
 for (let i = 0; i < rows.length; i++) {
  const row = rows[i];
  if (!row || typeof row !== 'object' || typeof row.ok !== 'boolean') {
   fail(`row[${i}].ok должен быть boolean`);
  }
  if (!row.ok) {
   if (typeof row.reason !== 'string' || !row.reason.trim()) {
    fail(`У отказа row[${i}] отсутствует причина`);
   }
   continue;
  }
  validateOkRow(row, base, i);
  candidates.push({idx: i, row});
 }

 if (!candidates.length) return {minimal: -1, quality: -1};
 return {
  minimal: pickBest(candidates, 'minimal'),
  quality: pickBest(candidates, 'quality'),
 };
}
