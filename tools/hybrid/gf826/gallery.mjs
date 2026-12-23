import assert from 'node:assert/strict';
import { renameSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { build as buildGf825 } from '../gf825/gallery.mjs';

const REASON_RU = Object.freeze({
  applied: 'Потеря исходных деталей',
  outlets: 'Меньше выпусков водостока',
  обзор: 'Ухудшилась приватность',
  геометрия: 'Нарушена геометрия',
  свет: 'Снизилась освещённость',
});

function explain(reason) {
  if (!reason) return '';
  return String(reason)
    .split(/;\s*/)
    .map((s) => s.trim())
    .filter(Boolean)
    .map((s) => REASON_RU[s] ?? s)
    .join(', ');
}

function mustReplace(src, target, replacement, label) {
  if (!src.includes(target)) {
    throw new Error(`GF8.26 replacement failed (${label}): target not found`);
  }
  return src.replace(target, replacement);
}

function attempts(doc, order, budget) {
  const out = [];
  for (const i of order.slice(0, budget)) {
    out.push(doc.rows[i]);
    if (doc.rows[i].ok) break;
  }
  return out;
}

export function describe({ repair: r, ok, extra, reason, a }) {
  if (!r) {
    return { label: 'Обычный монтаж', ok, extra, reason: explain(reason), a: ok ? a : null };
  }
  const parts = [];
  const oldParts = [
    r.spacing && 'Шаг реек или торцов',
    r.boards && 'Сохранить число досок',
    r.fold && 'Складные ставни',
  ].filter(Boolean);
  if (oldParts.length > 0) {
    const wallNote =
      Array.isArray(r.walls) && r.walls.length > 0
        ? ` · стены ${r.walls.map((w) => w + 1).join(', ')}`
        : '';
    parts.push(oldParts.join(' и ') + wallNote);
  }
  if (r.link) {
    const linkParts = [
      r.link.shade && 'Подгонка ламелей и рольставней',
      r.link.pilaster && 'Подгонка пилястр',
    ].filter(Boolean);
    if (linkParts.length === 0 && Array.isArray(r.link.anchors) && r.link.anchors.length > 0) {
      linkParts.push('Сохранение деталей при расширении окон');
    }
    const linkWalls =
      Array.isArray(r.link.walls) && r.link.walls.length > 0
        ? ` · стены ${r.link.walls.map((w) => w + 1).join(', ')}`
        : '';
    parts.push((linkParts.join(' и ') || 'Сохранение деталей при расширении окон') + linkWalls);
  }
  const label = parts.join(' · ') || 'Обычный монтаж';
  return { label, ok, extra, reason: explain(reason), a: ok ? a : null };
}

export function galleryCase(item, doc, order, render, projectFor) {
  const { id, project } = item;
  const net = attempts(doc, order.net, 2);
  const rule = attempts(doc, order.rule, 2);
  const n = net[0]?.ok ? net[0] : null;
  const r = rule[0]?.ok ? rule[0] : null;
  const draw = (row) => render(id, project, row ? projectFor(project, row) : project);
  const first = draw(n || r);
  const second = n && r && n.hash !== r.hash ? draw(r) : first;
  const walls = first.map(({ wall, old, best }, i) => {
    assert.equal(old, second[i].old);
    return { wall, old, net: n ? best : old, rule: r ? second[i].best : old };
  });

  const oldPossible = doc.rows.some((row) => row.ok && !row.repair?.link);
  const newPossible = doc.rows.some((row) => row.ok);
  const issues = [];
  if (!doc.rows.length) {
    issues.push(
      'Все группы окон исключены до примерки. ' + Object.keys(doc.blocked || {}).map(explain).join(' · ')
    );
  } else if (!newPossible) {
    issues.push(
      'В прежнем и новом наборах все варианты отклонены. ' +
        [...new Set(doc.rows.map((row) => explain(row.reason)))].join(' · ')
    );
  } else {
    if (!oldPossible) {
      issues.push(
        'Прежние варианты не прошли проверки. Подгонка деталей позволила выполнить просьбу.'
      );
    }
    if (!net.some((row) => row.ok) || !rule.some((row) => row.ok)) {
      issues.push('В наборе есть допустимое решение за пределами попыток одного или обоих методов.');
    }
  }

  return {
    id,
    net: net.map(describe),
    rule: rule.map(describe),
    possible: newPossible,
    issues,
    walls,
  };
}

export function annotate(c, rows, details) {
  assert.equal(rows.length, details.length);
  const gain = c.possible && !rows.some(r => r.ok && !r.repair?.link);
  const less = new Set(), more = new Set(), geometry = new Set();
  for (const [i, d] of details.entries()) {
    assert.equal(d.index, i);
    assert.equal(rows[i].reason, d.reason);
    if (gain && rows[i].repair?.link) continue;
    for (const part of d.lost ?? []) less.add(part.label + ' · стена ' + part.wall);
    for (const part of d.added ?? []) more.add(part.label + ' · стена ' + part.wall);
    for (const label of d.geometry ?? []) geometry.add(label);
  }
  const issues = [...c.issues];
  if (gain || !c.possible) {
    if (less.size) issues.push('В отклонённых вариантах уменьшилось число элементов. ' + [...less].join(', '));
    if (more.size) issues.push('В отклонённых вариантах добавились элементы. ' + [...more].join(', '));
    if (geometry.size) issues.push('Новые замечания по геометрии. ' + [...geometry].join(', '));
  }
  return {...c, gain, issues};
}

export function build(data) {
  let html = buildGf825(data);
  html = mustReplace(
    html,
    '<title>Выбор первой попытки · GF8.25</title>',
    '<title>Выбор первой попытки и сохранение деталей · GF8.26</title>',
    'title'
  );
  html = mustReplace(
    html,
    '<strong>ИТМО / GF8.25</strong><span>Сеть MLP против правила · 1 и 2 попытки</span>',
    '<strong>ИТМО / GF8.26</strong><span>Приоритет минимума сторонних правок · сохранение деталей при расширении окон</span>',
    'header'
  );
  html = mustReplace(
    html,
    '<p>Задача — расширить все окна гостиных на 10 см с сохранением декора, света в контрольных точках и композиции. Обученная сеть MLP выбирает вариант по признакам дома до проб, допустимость проверяет код.</p>',
    '<p>Задача — расширить все окна гостиных на 10 см и сохранить детали фасада. Сначала пробуем варианты с минимумом изменений в других комнатах. Можно подогнать ламели, рольставни и пилястры. Обученная сеть MLP выбирает вариант по признакам дома до проб, допустимость проверяет код.</p>',
    'intro'
  );
  html = mustReplace(
    html,
    '<footer>Синтетические дома. Эксперимент GF8.25. Сеть MLP выбирает вариант по признакам дома до проб, допустимость проверяет код. Инженерная пригодность и строительные нормы не проверялись.</footer>',
    '<footer>Синтетические дома. Эксперимент GF8.26. Приоритет минимума сторонних правок. Сеть MLP выбирает вариант по признакам дома до проб, допустимость проверяет код. Инженерная пригодность и строительные нормы не проверялись.</footer>',
    'footer'
  );
  html = mustReplace(html, 'let curIdx=initial;',
    'const gain=cases.findIndex(c=>c.gain); let curIdx=gain<0?initial:gain;', 'initial');
  html = mustReplace(html, 'opt.value=key;',
    'opt.value=key; opt.disabled=!filters[key].length;', 'empty filters');
  return html;
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const { root, panel, projectFor } = await import('./run.mjs');
  const { render } = await import('../gf823/render.mjs');
  const { read } = await import('../gf88/scan.mjs');
  const { save } = await import('../gf82/run.mjs');

  const items = panel(false);
  const orders = read(`${root}order.json`);
  assert.equal(items.length, 48);
  const docs = items.map(({ id, key }) => {
    const doc = read(`${root}test/${id}.json`);
    assert.equal(doc.id, id);
    assert.equal(doc.key, key);
    return doc;
  });
  const cases = items.map((item, i) => galleryCase(item, docs[i], orders[item.id], render, projectFor));
  const details = read(root+'details.json');
  const payload = { cases: cases.map((c,i) => annotate(c, docs[i].rows, details[c.id])) };
  save(`${root}gallery.json`, payload);
  const tmp = `${root}index.${process.pid}.tmp`;
  writeFileSync(tmp, build(payload), 'utf8');
  renameSync(tmp, `${root}index.html`);
}
