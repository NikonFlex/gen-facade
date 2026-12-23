import assert from 'node:assert/strict';
import { readFileSync, renameSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { build as buildGf823 } from '../gf823/gallery.mjs';

function mustReplace(src, target, replacement, label) {
  if (!src.includes(target)) {
    throw new Error(`GF8.24 replacement failed (${label}): target not found`);
  }
  return src.replace(target, replacement);
}

function verifyRepair(data) {
  assert(data && Array.isArray(data.cases) && data.cases.length > 0, 'Нет домов');
  for (const c of data.cases) {
    assert(typeof c.repair === 'string', `${c.id}: поле repair должно быть строкой`);
  }
}

export function build(data) {
  verifyRepair(data);
  let html = buildGf823(data);

  html = mustReplace(
    html,
    '<title>Окна одного дома · GF8.23</title>',
    '<title>Окна и монтаж декора · GF8.24</title>',
    'title'
  );

  html = mustReplace(
    html,
    '.b-blocked{background:var(--sand);color:var(--orange)}',
    '.b-blocked{background:var(--sand);color:var(--orange)}\n.repair-note{padding:8px 13px;background:var(--mint);color:var(--green);border-left:3px solid var(--green);margin:0 0 12px;font-size:14px}',
    'repair-note css'
  );

  html = mustReplace(
    html,
    '<strong>ИТМО / GF8.23</strong><span>Согласованное расширение окон (+10 см во всех гостиных)</span>',
    '<strong>ИТМО / GF8.24</strong><span>Эксперимент · расширение окон (+10 см в гостиных) и монтаж декора</span>',
    'header'
  );

  html = mustReplace(
    html,
    '<p>Сравниваем прежнее решение GF8.22 и расширение всех окон гостиных на 10 см с допустимым согласованием окон на других стенах. Ставни и отделка исходного варианта защищены. Сохраняется лимит трёх размеров окон на весь дом.</p>',
    '<p>Сравниваем прежнее решение GF8.23 и новые прибавки +10 см в гостиных. Сохраняются количество и привязка декора, применяется согласованный шаг реек и торцов балок или адаптация ставней. Изолированный эксперимент без инженерной проверки.</p>',
    'intro'
  );

  html = mustReplace(
    html,
    '<div class="meta" id="caseMeta"></div>',
    '<div class="meta" id="caseMeta"></div>\n<div class="repair-note" id="repairNote" hidden></div>',
    'repairNote element'
  );

  html = mustReplace(
    html,
    '<span>Прежний вариант (GF8.22)</span>',
    '<span>Прежний вариант (GF8.23)</span>',
    'old card title'
  );

  html = mustReplace(
    html,
    '<span>Новый вариант (GF8.23)</span>',
    '<span>Новый вариант (GF8.24)</span>',
    'best card title'
  );

  html = mustReplace(
    html,
    '<footer>Синтетические дома. Исследовательские варианты. Ставни и отделка прежнего решения защищены. Инженерная пригодность, конструкции и строительные нормы не проверялись.</footer>',
    '<footer>Синтетические дома. Эксперимент GF8.24. Сохраняются количество и привязка декора. Инженерная проверка, расчёт конструкций и строительные нормы не выполнялись.</footer>',
    'footer'
  );

  html = mustReplace(
    html,
    '"prior":"Уже было в GF8.22","gain":"Добавлено в GF8.23"',
    '"prior":"Уже было в GF8.23","gain":"Добавлено в GF8.24"',
    'payload statuses'
  );

  html = mustReplace(
    html,
    " gain:'Добавлено в GF8.23',\n extra:'С доп. правкой для согласования',\n prior:'Уже было в GF8.22',",
    " gain:'Добавлено в GF8.24',\n extra:'С доп. правкой для согласования',\n prior:'Уже было в GF8.23',",
    'filter labels'
  );

  html = mustReplace(
    html,
    "  ['Прежний (GF8.22)',`${summary.oldFull}/${summary.total}`,pct(summary.oldS),pct(summary.oldA)],\n  ['Новый (GF8.23)',`${summary.bestFull}/${summary.total}`,pct(summary.bestS),pct(summary.bestA)],",
    "  ['Прежний (GF8.23)',`${summary.oldFull}/${summary.total}`,pct(summary.oldS),pct(summary.oldA)],\n  ['Новый (GF8.24)',`${summary.bestFull}/${summary.total}`,pct(summary.bestS),pct(summary.bestA)],",
    'summary table rows'
  );

  html = mustReplace(
    html,
    ' meta.append(badge,info);',
    ` meta.append(badge,info);
 const repairEl=get('repairNote');
 if(c.repair){
  repairEl.hidden=false;
  repairEl.textContent=c.repair;
 }else{
  repairEl.hidden=true;
  repairEl.textContent='';
 }`,
    'render repairNote'
  );

  html = mustReplace(html, 'function pickWall(c){',
    'function pickWall(c){\n if(c.repairWall)return c.repairWall;', 'repair wall');
  return html;
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const root = 'outputs/gf824/';
  const tmp = `${root}index.${process.pid}.tmp`;
  const data = JSON.parse(readFileSync(`${root}gallery.json`, 'utf8'));
  writeFileSync(tmp, build(data), 'utf8');
  renameSync(tmp, `${root}index.html`);
}
