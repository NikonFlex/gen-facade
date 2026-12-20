import {recessImage} from './recesses.mjs';
import {viewImage} from './views.mjs';
import {plotImage} from './orientation.mjs';
import {sightImage} from './sightlines.mjs';
import {shadeImage} from './shade.mjs';
import {approachImage} from './approach.mjs';
import {roofImage} from './roofview.mjs';
import {lineImage} from './linework.mjs';
import {readFileSync,writeFileSync,mkdirSync,renameSync,mkdtempSync,existsSync,rmSync} from 'node:fs';
import {dirname,join} from 'node:path';
import {generate,sheet,sample} from './core.mjs';
const [catalog,output,settings,amount,mode]=process.argv.slice(2);
const read=file=>JSON.parse(readFileSync(file,'utf8'));
const lib=read(catalog),input=settings?read(settings):{};
if(!input||typeof input!=='object'||Array.isArray(input))throw Error('Нужен объект настроек');
if(!Number.isInteger(+amount)||+amount<1||+amount>10000)throw Error("Некорректный размер серии");
if(input.fixed&&+amount>1)throw Error("Для закреплённых проёмов задайте count=1");
const first=Object.hasOwn(input,"seed")?input.seed:lib.defaults.seed;
if(!Number.isInteger(first)||first<0||first>lib.limits.seed[1])throw Error("Неверный seed");
if(!['layout','mix','holdout'].includes(mode))throw Error('Неизвестный режим');
if(mode!=='layout'){
 if(!Object.hasOwn(lib.plans,lib.holdout))throw Error('Не задан контрольный план');
 lib.plans=Object.fromEntries(Object.entries(lib.plans).filter(([id])=>(id===lib.holdout)===(mode==='holdout')));
 if(!Object.keys(lib.plans).length)throw Error('Нет планов для генерации');
}
const log=[];
if(existsSync(output))throw Error('Выберите новую папку для серии');
mkdirSync(dirname(output),{recursive:true});
const tmp=mkdtempSync(join(dirname(output),'.batch-'));
try{
 for(let i=0;i<Number(amount);i++){
  const seed=(first+i)%(lib.limits.seed[1]+1);
  const {house:h,reasons}=mode!=='layout'?sample(lib,seed):{house:generate(lib,{...input,seed}),reasons:[]};
  log.push({seed,mode,plan:h.c.points?'custom':h.c.plan,roof:h.c.roof,reasons});
  const name=join(tmp,'house-'+h.c.seed);
  writeFileSync(name+'.json',JSON.stringify(h,null,2));
  writeFileSync(name+'.svg',sheet(h));
  if(h.metrics.lines)writeFileSync(name+'.lines.svg',lineImage(h));
  if(h.metrics.roofView)writeFileSync(name+'.roof.svg',roofImage(h));
  if(h.metrics.views)writeFileSync(name+'.views.svg',viewImage(h));
  if(h.metrics.plot)writeFileSync(name+'.plot.svg',plotImage(h));
  if(h.metrics.sightlines)writeFileSync(name+'.axes.svg',sightImage(h));
  if(h.metrics.daylight)writeFileSync(name+'.light.svg',sightImage(h,true));
  for(const r of h.metrics.recesses)if(r.items.length)writeFileSync(name+'.recess-'+r.floor+'.svg',recessImage(h,r.floor));
  if(h.metrics.approach)writeFileSync(name+'.site.svg',approachImage(h));
  h.metrics.shade?.hours.forEach((_,i)=>writeFileSync(name+'.shade-'+i+'.svg',shadeImage(h,i)));
  writeFileSync(name+'.settings.json',JSON.stringify(h.c,null,2));
 }
 writeFileSync(join(tmp,'manifest.json'),JSON.stringify(log,null,2));
 renameSync(tmp,output);
}catch(error){
 rmSync(tmp,{force:true,recursive:true});
 throw error;
}
