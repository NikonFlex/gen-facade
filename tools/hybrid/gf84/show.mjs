import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {patchSlope} from './slope.mjs';
import {select} from './policy.mjs';
import {buildGallery} from './gallery/build.mjs';
import {save} from '../gf82/run.mjs';
import {read} from '../gf83/run.mjs';

const root='outputs/gf84';
const web=root+'/web';
const file=path=>readFileSync(path,'utf8');

export function appendTurn(h,row) {
 assert.equal(row.id,h.id);
 assert.equal(row.trials[0].hash,h.trials[h.picks.tint].hash);
 assert.equal(select(row.trials),row.pick);
 h.turnNote=row.skip?'Поворот не проверяли. '+row.skip+'.':
  row.pick?'': 'Поворот проверили. Ни один вариант не прошёл обязательные проверки.';
 h.picks.turn=row.pick?h.trials.length+row.pick-1:h.picks.tint;
 for(const t of row.trials.slice(1)) {
  const reason=t.ok?'':[...new Set(t.issues)].join(' ');
  h.trials.push({...t,phase:'turn',reason});
 }
}

function extendStudio() {
 const src=file(root+'/studio.html');
 const marker='"gf-core": "data:text/javascript;base64,';
 const chunk=src.split(marker)[1].split('"')[0];
 const core=patchSlope(Buffer.from(chunk,'base64').toString());
 const html=patchSlope(src).replace(marker+chunk,marker+Buffer.from(core).toString('base64'));
 writeFileSync(web+'/studio/index.html',html);
}

function edit(name,pairs) {
 let src=file(web+'/'+name);
 for(const [a,b] of pairs) {
  assert.equal(src.split(a).length,2,a);
  src=src.replace(a,b);
 }
 writeFileSync(web+'/'+name,src);
}

function interfaceFiles() {
 buildGallery();
 extendStudio();
 edit('schema.mjs',[
  ["  { id: 'tint', label: '4. + Цвет входа', short: '4. + Цвет входа' },",
   "  { id: 'tint', label: '4. + Цвет входа', short: '4. + Цвет входа' },\n  { id: 'turn', label: '5. + Поворот ската', short: '5. + Поворот' },"],
  ["  { id: 'has_exception',","  { id: 'turn_win', label: 'Помог поворот' },\n  { id: 'has_exception',"],
  ["  'input.gf84Tint':","  'input.gf84Slope': 'направление ската',\n  'input.gf84Tint':"],
  ['Исследовательская проверка зависимостей крыши и видимости входа.', 'Пятый режим — дополнительный опыт на тех же домах после основного сравнения.']
 ]);
 edit('app.mjs',[[ '  renderIssues(trial);', `  renderIssues(trial);
  if (state.mode === 'turn' && house.turnNote) {
    const note = document.createElement('div');
    note.className = 'issue-card is-info';
    note.textContent = house.turnNote;
    el('issuesBox').prepend(note);
  }` ]]);
 edit('state.mjs',[["if (filter === 'has_exception')",
  "if (filter === 'turn_win') return beatsPick(h, 'turn', 'tint');\n    if (filter === 'has_exception')"]]);
}

function summarize(houses) {
 const chosen=houses.map(h=>h.trials[h.picks.turn]);
 const avg=k=>chosen.reduce((s,t)=>s+t[k],0)/houses.length;
 return {n:houses.length,s:avg('s'),a:avg('a'),full:chosen.filter(t=>t.s===100).length,
  cleanFull:chosen.filter(t=>t.s===100&&t.a===100).length,
  changed:houses.filter(h=>h.picks.tint!==h.picks.turn).map(h=>h.id),
  partial:houses.filter(h=>h.trials[h.picks.turn].s<100).map(h=>h.id)};
}

function main() {
 const data=read(web+'/data.json');
 const ledger=[['id','index','variant','ok','s','a','reason','missingWalls','selected','hash','angles','lost','axes']];
 const ids=read(root+'/results.json').partial;
 for(const h of data.houses) {
  h.trials=h.trials.filter(t=>t.phase!=='turn');
  h.picks.turn=h.picks.tint;
  h.turnNote='Оба пожелания выполнены в основном опыте. Поворот не требовался.';
  if(!ids.includes(h.id)) continue;
  const row=read(root+'/turn/'+h.id+'.json');
  appendTurn(h,row);
  if(row.skip) ledger.push([h.id,0,'skip',false,null,null,row.skip,null,false,null,null,null,null]);
  row.trials.slice(1).forEach((t,i)=>ledger.push([h.id,i+1,t.label,t.ok,t.s,t.a,t.reason,
   t.evidence.flow?.missingWalls,row.pick===i+1,t.hash,t.evidence.angles,t.evidence.lost,
   t.evidence.vents?.axes.map(a=>(a.wall+1)+'@'+a.u)]));
 }
 const summary=summarize(data.houses);
 data.summary.turn=summary;
 const decisions=ledger.slice(1).filter(row=>row[1]>0);
 save(root+'/turn-results.json',{summary,attempts:decisions.length,refused:decisions.filter(r=>!r[3]).length});
 writeFileSync(web+'/turn.tsv',ledger.map(row=>row.map(x=>String(x??'')||'-').join('\t')).join('\n')+'\n');
 interfaceFiles();
 save(web+'/data.json',data);
 console.log(summary);
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)main();
