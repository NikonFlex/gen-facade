import assert from 'node:assert/strict';

export const requests = {
 roof:'Хочу другую скатную крышу и дерево вокруг входа.',
 color:'Хочу палитру Falu Red и дерево у входа. Не меняйте окна и крышу.',
 garden:'Хочу на 5% больше света в самой тёмной гостиной и японский сад. Крышу не трогать.',
};
const maxLightGain = 0.05;
const ruleLabels = ['Отступы окон от углов','Ширина простенков','Пропорции окон',
 'Выпуски на нижних кромках','Сохранение материала пояса','Контраст у входа'];
const part = (label,max,value) => {
 assert.ok(typeof value==='boolean' || (Number.isFinite(value) && value>=0 && value<=1));
 return {label,max,points:max*Number(value)};
};

function goals(job,{signals,facts},base) {
 if (job==='garden') {
  assert.ok(Number.isFinite(base.living) && base.living>0 && Number.isFinite(signals.living));
  const gain = (signals.living-base.living)/(maxLightGain*base.living);
  return [part('Освещённость гостиной +5%',70,Math.max(0,Math.min(1,gain))),
   part('Японский сад',30,facts.japanese)];
 }
 assert.ok(job==='roof'||job==='color');
 return [job==='roof'?part('Другая скатная крыша',50,facts.roofChanged):part('Палитра Falu Red',50,facts.red),
  part('Дерево вокруг входа',50,facts.wood)];
}

export function score(job,row,base) {
 const {facts:f,signals:{checks}} = row;
 assert.ok(checks.length===3 && checks.every(x=>Number.isInteger(x)&&x>=0));
 const flags = [...checks.map(n=>n===0), f.covered, f.belt, f.contrast];
 assert.ok(flags.every(x=>typeof x==='boolean'));
 const rules = flags.map((pass,i)=>({label:ruleLabels[i],pass}));
 const parts = goals(job,row,base);
 return {parts,rules,s:parts.reduce((s,p)=>s+p.points,0),a:100*flags.filter(Boolean).length/flags.length};
}

const utility = r=>7*r.s+3*r.a;
const distance = r=>(100-r.s)**2+(100-r.a)**2;
const dominates = (x,y)=>x.s>=y.s && x.a>=y.a && (x.s>y.s||x.a>y.a);

export function choose(rows) {
 assert.ok(rows[0]?.ok && rows.length>=2);
 const ids = rows.flatMap((r,i)=>r.ok===true?[i]:[]);
 for (const i of ids) {
  assert.ok([rows[i].s,rows[i].a].every(x=>Number.isFinite(x)&&x>=0&&x<=100));
 }
 const front = ids.filter(i=>!ids.some(j=>dominates(rows[j],rows[i])));
 const fewest = (i,j)=>rows[i].fields.length-rows[j].fields.length||i-j;
 const customer = (i,j)=>rows[j].s-rows[i].s||rows[j].a-rows[i].a||fewest(i,j);
 const best = (list,cmp)=>list.slice().sort(cmp)[0];
 const picks = {
  direct:best(ids.filter(i=>i<=1),customer),
  customer:best(ids,customer),
  weighted:best(ids,(i,j)=>utility(rows[j])-utility(rows[i])||customer(i,j)),
  pareto:best(front,(i,j)=>distance(rows[i])-distance(rows[j])||customer(i,j)),
 };
 return {picks,front,withoutA:best(ids,(i,j)=>rows[j].s-rows[i].s||fewest(i,j))};
}
