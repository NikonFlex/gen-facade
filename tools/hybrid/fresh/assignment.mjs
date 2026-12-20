// Назначения заранее заданы для 12 мест. Цифры 0 и 1 обозначают варианты внутри плана.
export const PROTOCOL='gf783-pair-2';
function requireSlot(slot){
 if(!Number.isInteger(slot)||slot<0||slot>=12)throw Error('Номер места вне диапазона');
}
const rotate=(order,slot)=>[...order.slice(slot%order.length),...order.slice(0,slot%order.length)];
export function schedule(slot){
 requireSlot(slot);
 const cohort=Math.floor(slot%6/3);
 const order=rotate([0,4,7,3,6,1,2,5],slot);
 if(slot%3===1)[order[0],order[2]]=[order[2],order[0]];
 const trials=order.map(index=>{
  const left=(slot+(index>>1))%2;
  return {index,type:'main',left,right:1-left,color:(index+(index>>1)+cohort)%2};
 });
 const target=trials[slot%3===1?2:0];
 const control=trials[1];
 const same={...control,type:'same',right:control.left};
 const reverse={...target,type:'reverse',left:target.right,right:target.left};
 const early=slot%2===0&&slot%3!==1;
 trials.splice(4+slot%3,0,early?reverse:same);
 trials.splice(7+slot%3,0,early?same:reverse);
 return trials;
}
export function entries(slot){
 requireSlot(slot);
 return rotate([6,5,7,4],slot>>1).map(index=>({
  index,type:'entry',show:(slot+(index>>1))%2===0
 }));
}
export function begin(slot,hash,id,task='pairs',prior=false){
 requireSlot(slot);
 if(!['pairs','entry'].includes(task))throw Error('Неверное задание');
 return {protocol:PROTOCOL,slot,hash,id,task,prior,answers:[]};
}
export function order(state){
 return state.task==='entry'?entries(state.slot):schedule(state.slot);
}
function check(v,task){
 if(task==='entry'){
  if(![0,1,'skip'].includes(v.pick))throw Error('Выберите дверь или пропустите');
 }else if(v.pick==='skip'){
  if(v.left!==null||v.right!==null)throw Error('При пропуске нет оценок');
 }else if(!['left','right','tie'].includes(v.pick)||typeof v.left!=='boolean'||typeof v.right!=='boolean'){
  throw Error('Оцените оба варианта и укажите выбор');
 }
}
export function answer(state,v,elapsed){
 const position=state.answers.length;
 const trial=order(state)[position];
 if(!trial||!Number.isFinite(elapsed)||elapsed<0)throw Error('Проверьте время и длину серии');
 check(v,state.task);
 const response={pick:v.pick,elapsed,position,trial};
 if(state.task==='pairs')Object.assign(response,{left:v.left,right:v.right});
 return {...state,answers:[...state.answers,response]};
}
export function validate(state,hash){
 try{
  if(state.protocol!==PROTOCOL||!hash||hash!==state.hash||typeof state.id!=='string'||!state.id.trim())return false;
  if(typeof state.prior!=='boolean')return false;
  let replay=begin(state.slot,hash,state.id,state.task,state.prior);
  for(const a of state.answers)replay=answer(replay,a,a.elapsed);
  return JSON.stringify(replay)===JSON.stringify(state);
 }catch{return false}
}
export function canonical(trial,v){
 if(trial.left===trial.right)throw Error('Тождественный контроль не голосует');
 const pick=['tie','skip'].includes(v.pick)?v.pick:trial[v.pick];
 return {pick,ok:trial.left?[v.right,v.left]:[v.left,v.right]};
}
