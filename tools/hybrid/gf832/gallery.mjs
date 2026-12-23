import assert from 'node:assert/strict';
import { readFileSync, renameSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { build as buildGf831 } from '../gf831/gallery.mjs';

function mustReplace(src, target, replacement, label) {
  if (!src.includes(target)) {
    throw new Error(`GF8.32 replacement failed (${label}): target not found`);
  }
  return src.replace(target, replacement);
}

export function pickInitial(cases) {
  assert(Array.isArray(cases) && cases.length > 0, 'Нет домов');
  const newRule = cases.findIndex((c) => !c.methods.old.ok && c.methods.rule.ok);
  if (newRule >= 0) return newRule;
  const diffRuleNet = cases.findIndex(
    (c) =>
      c.methods.rule.ok !== c.methods.net.ok ||
      c.methods.rule.action !== c.methods.net.action ||
      c.methods.rule.extra !== c.methods.net.extra
  );
  if (diffRuleNet >= 0) return diffRuleNet;
  const okRule = cases.findIndex((c) => c.methods.rule.ok);
  return okRule >= 0 ? okRule : 0;
}

export function build(data) {
  const initialIdx = pickInitial(data.cases);
  let html = buildGf831(data);

  html = mustReplace(
    html,
    '<title>Новое меню правок и порог 75% · GF8.31</title>',
    '<title>Адаптация декора и учёт цены · GF8.32</title>',
    'title'
  );

  html = mustReplace(
    html,
    '<strong>ИТМО / GF8.31</strong><span>Расширение окон гостиной на +10 см · цель 75% на 48 новых домах 671</span>',
    '<strong>ИТМО / GF8.32</strong><span>Адаптация декора и учёт цены · 48 домов 681</span>',
    'header'
  );

  html = mustReplace(
    html,
    '<h1>Новое меню правок и порог 75%</h1>',
    '<h1>Адаптация декора и выбор с учётом цены</h1>',
    'h1'
  );

  html = mustReplace(
    html,
    '<p>Задача — расширить все окна гостиной на 10 см. Сначала идут 2 попытки прежнего правила GF8.30 со складными ставнями. При отказе добавляются 2 пробы нового меню — эвристикой или сетью MLP. Сдвиги центра, изменение подоконника и окна других комнат требуют согласования.</p>',
    '<p>Задача — расширить все окна гостиной на 10 см. У каждого метода до четырёх попыток. Первые две общие. Если они не подошли, правило GF8.31 продолжает прежний поиск, а правило и сеть GF8.32 могут подогнать декор. Цена правки учитывает окна других комнат, подъём подоконников и сдвиг осей. Полный просмотр проверяет объединение трёх меню. Сдвиги центра, изменение подоконника и окна других комнат требуют согласования.</p>',
    'intro'
  );

  html = mustReplace(
    html,
    '<aside id="issues" hidden><strong>Причины отказов и ограничения</strong><ul></ul></aside>',
    '<aside id="issues" hidden><strong>Причины проб разных методов и ограничения</strong><ul></ul></aside>',
    'issues header'
  );

  html = mustReplace(
    html,
    '<h2>Сводка по 48 новым домам 671</h2>',
    '<h2>Сводка по 48 домам 681</h2>',
    'summary heading'
  );

  html = mustReplace(
    html,
    '<footer>Синтетические дома. Исследование GF8.31. Сдвиги центра, изменение подоконника и окна других комнат требуют согласования. Допустимость контролирует код, инженерные нормы не проверялись.</footer>',
    '<footer>Синтетические дома. Исследование GF8.32. Сдвиги центра, изменение подоконника и окна других комнат требуют согласования. Допустимость контролирует код, инженерные нормы не проверялись.</footer>',
    'footer'
  );

  html = mustReplace(
    html,
    '"methodLabels":{"net":"MLP (новое меню)","rule":"Эвристика (новое меню)","best":"Полный просмотр","old":"Прежнее правило (GF8.30)"}',
    '"methodLabels":{"rule":"Правило + декор","net":"MLP + цена","best":"Полный просмотр (3 меню)","old":"Прежнее правило (GF8.31)"}',
    'methodLabels'
  );

  html = mustReplace(
    html,
    "const methodOrder=['net','rule','best','old'];",
    "const methodOrder=['rule','net','best','old'];",
    'methodOrder'
  );

  html = mustReplace(
    html,
    "let curIdx=initial;\nlet curMethod=initialMethod;",
    `let curIdx=${initialIdx};\nlet curMethod='rule';`,
    'default selection'
  );

  html = mustReplace(
    html,
    "b.textContent=c.oldPossible?'Достижимо в старом наборе':c.possible?'Новое решение в GF8.31':'Без решения в обоих наборах';",
    "b.textContent=c.oldPossible?'Достижимо в прежнем наборе':c.possible?'Новое решение в GF8.32':'Без решения в трёх меню';",
    'case badge'
  );

  return html;
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const root = 'outputs/gf832/';
  const tmp = `${root}index.${process.pid}.tmp`;
  const data = JSON.parse(readFileSync(`${root}gallery.json`, 'utf8'));
  writeFileSync(tmp, build(data), 'utf8');
  renameSync(tmp, `${root}index.html`);
}
