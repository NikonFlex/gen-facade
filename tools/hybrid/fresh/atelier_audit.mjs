import {readFileSync,writeFileSync} from 'node:fs';
import {audit,rules,decisions} from './atelier_rules.mjs';

const dest='tmp/hybrid/fresh/handout/atelier/';
const homes=JSON.parse(readFileSync(dest+'homes.json'));
const codes=Object.keys(rules).sort();
const questions=readFileSync('docs/ijs/criteria.tsv','utf8').trim().split('\n').slice(1).map(s=>s.split('\t')[0]);
if(questions.length!==85||codes.some(c=>!questions.includes(c))||new Set(homes.map(h=>h.id)).size!==320||homes.length!==320)throw Error('Состав серии или карточек изменился');
const table=[['id','match','checked','different','inapplicable','unmeasured',...codes]];
for(const h of homes){
 const result=audit(h,homes.filter(o=>o.plan===h.plan));
 const marks=codes.map(c=>result[c][0]===null?'NA':Number(result[c][0]));
 const n=v=>marks.filter(a=>a===v).length;
 table.push([h.id,n(1),n(1)+n(0),n(0),n('NA'),questions.length-codes.length,...marks]);
}
const data=table.map(row=>row.join('\t')+'\n').join('');
writeFileSync('docs/hybrid/atelier-rules.tsv',data);
writeFileSync(dest+'atelier-rules.tsv',data);
writeFileSync(dest+'rules.json',JSON.stringify(rules));
writeFileSync(dest+'decisions.json',JSON.stringify(Object.fromEntries(homes.map(h=>[h.id,decisions(h)]))));
