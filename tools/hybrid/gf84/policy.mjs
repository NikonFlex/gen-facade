import {options} from '../gf8/linked/options.mjs';
import {best} from '../gf83/run.mjs';

export const select=trials=>best(trials,trials.map((_,i)=>i));

export function gate(rec,decor,applied) {
 if(!rec.applied.includes(127)||!rec.applied.includes(128)) return 'В исходнике не подтверждены парапет и вентиляция';
 if(rec.codes.includes(127)||decor.required?.includes(127)||decor.locks?.some(x=>x.id===127))
  return 'Парапет обязателен для исходного проекта';
 const lost=rec.applied.filter(i=>i!==127&&!applied.includes(i));
 if(lost.length) return 'Утрачены исходные детали '+lost.join(', ');
 const missing=[109,111,116,117,118,119,128].filter(i=>!applied.includes(i));
 return missing.length?'Не хватает деталей новой кровли '+missing.join(', '):'';
}

export function menu(parent,vent) {
 const proposals=[];
 for(const target of ['gable','shed']) {
  if(target===parent.input.roof) continue;
  const forms=options(parent,target);
  const first=forms.find(t=>t.name==='no_fold')??forms.find(t=>t.name==='compat')??forms[0];
  const complete=forms.find(t=>t.name==='compat_decor')??first;
  for(const opt of new Set(vent?[complete]:[first,complete])) {
   for(const rise of [1,1.3,1.6]) {
    const p=structuredClone(opt.project);
    p.input.rise=rise;
    if(vent) p.input.gf84Vent=true;
    proposals.push(p);
   }
  }
 }
 return proposals;
}
