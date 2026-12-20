// Один респондент, два последовательных просмотра.
const pick=n=>Math.floor(crypto.getRandomValues(new Uint32Array(1))[0]/2**32*n);
function shuffle(keys){
 const pool=[...keys],order=[];
 while(pool.length)order.push(...pool.splice(pick(pool.length),1));
 return order;
}
export function start(deck,role){
 const keys=Object.keys(deck.cards);
 if(keys.length<3||!['architect','owner','other'].includes(role))throw Error('Проверьте роль и колоду');
 const order=shuffle(keys);
 const position=2+pick(keys.length-1);
 order.splice(position,0,order[pick(position-1)]);
 return {id:crypto.randomUUID(),version:deck.version,role,order,originals:shuffle(keys),answers:[],
         opened:Date.now(),stage:'blind',disclosed:false};
}
export function current(state){
 const i=state.answers.length;
 return i<state.order.length?state.order[i]:state.originals[i-state.order.length];
}
function required(s){
 return typeof s==='string'&&s.trim().length>0;
}
function check(record,stage){
 const r=record;
 if(!Array.isArray(r.ratings)||r.ratings.length!==5||r.ratings.some(v=>!['accept','edit','unknown','na'].includes(v))
    ||!Array.isArray(r.notes)||r.notes.length!==5||!r.notes.every(required))throw Error('Оцените все пять групп и поясните каждый ответ');
 if(!['low','mid','high'].includes(r.confidence)||!['keep','edit','unclear'].includes(r.decision)
    ||!required(r.weak)||!required(r.reason))throw Error('Нужны общее решение, причина, слабое место и уверенность');
 if((r.decision==='edit'||r.ratings.includes('edit'))&&!required(r.repair))throw Error('Укажите минимальную переделку');
 if(stage==='blind'){
  if(!['yes','no','maybe'].includes(r.known))throw Error('Укажите, знаком ли вам этот проект');
 }else{
  if(!['yes','no'].includes(r.seen)||!['clear','conflict','unknown'].includes(r.defect)
     ||!required(r.document))throw Error('Укажите доступность и качество исходных листов');
  if(r.seen==='no'&&(r.decision!=='unclear'||r.defect!=='unknown'||r.ratings.some(v=>v!=='unknown')))
   throw Error('При недоступных листах выберите «Неясно» по всем группам, дому и документам');
 }
}
export function submit(state,fields,now=Date.now()){
 if(!current(state)||state.stage==='done')throw Error('Просмотр завершён');
 if(now<state.opened)throw Error('Проверьте время устройства');
 check(fields,state.stage);
 const answer={...structuredClone(fields),stage:state.stage,key:current(state),elapsed:now-state.opened};
 const answers=[...state.answers,answer];
 const stage=answers.length<state.order.length?'blind':
             answers.length<state.order.length+state.originals.length?'sheets':'done';
 return {...state,stage,answers,opened:now};
}
export function validate(state,deck){
 try{
  const {version,originals,order,answers,role}=state;
  const keys=Object.keys(deck.cards);
  const same=items=>keys.every(k=>items.includes(k))&&items.every(k=>keys.includes(k));
  if(version!==deck.version||!same(originals)||!same(order)||order.length!==keys.length+1||originals.length!==keys.length
     ||!['architect','owner','other'].includes(role)||typeof state.id!=='string'||!Number.isFinite(state.opened)
     ||typeof state.disclosed!=='boolean'||order.some((k,i)=>k===order[i+1]))return false;
  const path=[...order,...originals];
  for(const [i,r] of answers.entries()){
   if(i>=path.length||r.key!==path[i]||r.stage!==(i<order.length?'blind':'sheets')
      ||!Number.isFinite(r.elapsed)||r.elapsed<0)return false;
   check(r,r.stage);
  }
  return state.stage===(answers.length<order.length?'blind':answers.length<path.length?'sheets':'done');
 }catch{return false}
}

export function dimensions(deck){
 const views=Object.values(deck.cards).flatMap(c=>c.views);
 const width=Math.max(...views.map(v=>v.width))+.6;
 const baseline=Math.max(...views.flatMap(v=>v.crown.map(p=>p[1])))+.35;
 return {width,baseline,height:baseline+.27};
}
