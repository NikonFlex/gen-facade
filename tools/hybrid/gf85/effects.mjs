import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {play} from './policy.mjs';

export function ablated(records,houses) {
 const result={lastChanged:0,differentProjects:[],positive:0,negative:0,zero:0};
 for(const r of records) {
  const visual=r.runs.visual;
  const rows=houses[r.house].groups[visual.g];
  const neutral=play(rows,visual.g,visual.steps.slice(0,2),()=>0);
  result[visual.delta>0?'positive':visual.delta<0?'negative':'zero']++;
  if(neutral.steps.at(-1)!==visual.steps.at(-1))result.lastChanged++;
  if(rows[neutral.pick].hash!==visual.hash)result.differentProjects.push(r.id);
 }
 return result;
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url) {
 const root='outputs/gf85/';
 const {records,houses}=JSON.parse(readFileSync(root+'web/data.json'));
 const base=Object.values(houses).map(h=>h.groups[0][0]);
 const changes=records.filter(r=>r.runs.team.hash!==r.runs.visual.hash).map(r=>r.id);
 const rules=base[0].rules.map(({label},i)=>({
  label,failed:base.filter(t=>t.rules[i].pass===false).length,
  assessed:base.filter(t=>t.rules[i].pass!==null).length
 }));
 const result={blank:ablated(records,houses),changes,rules};
 writeFileSync(root+'effects.json',JSON.stringify(result,null,2)+'\n');
}
