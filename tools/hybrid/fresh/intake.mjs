// F32. Один новый комплект до появления паспорта. Проверки сведений из F8.
import {submit} from './panel.mjs';
const schema='gf783.desk.v1';
export function ensure(ok,message='Проверьте версию и содержимое карточки'){
 if(!ok)throw Error(message);
}
export function images(files){
 ensure(Array.isArray(files)&&files.length>0&&new Set(files).size===files.length&&
  files.every(k=>typeof k==='string'&&/^[a-f0-9]{64}$/.test(k)),'Нужны разные листы без повторов');
}
export function begin(key,role){
 images([key]);
 ensure(['architect','owner','other'].includes(role),'Выберите роль');
 return {version:schema,id:crypto.randomUUID(),key,role,stage:'blind',answers:[],train:false};
}
function location(pin,keys,answer){
 if(pin===null){
  ensure(answer!=='edit','Отметьте на листе фрагмент для каждой переделки');
  return null;
 }
 const {x,y,sheet}=pin;
 ensure(keys.includes(sheet)&&[x,y].every(n=>Number.isFinite(n)&&n>=0&&n<=1),'Проверьте метку фрагмента');
 return {x,y,sheet};
}
function contextFields(stage,fields){
 if(stage==='blind')return {known:fields.known};
 const {coverage,defect,document}=fields;
 ensure(Array.isArray(coverage)&&coverage.length===3&&coverage.every(v=>typeof v==='boolean'));
 return {coverage,defect,document,seen:'yes'};
}
export function record(card,sheets,fields,elapsed){
 images(sheets);
 const {stage,key}=card;
 ensure(stage==='blind'?sheets.length===1&&sheets[0]===key:stage==='sheets'&&!sheets.includes(key),
  'Во втором просмотре нужны исходные листы, отличные от схемы');
 ensure(Number.isFinite(elapsed)&&elapsed>=0);
 const {ratings,notes,confidence,decision,weak,reason,repair,pins}=fields;
 ensure(Array.isArray(pins)&&pins.length===5&&typeof repair==='string');
 const spots=pins.map((p,i)=>location(p,sheets,ratings[i]));
 const data={ratings,notes,confidence,decision,weak,reason,repair,pins:spots,sheets:[...sheets].sort(),
  ...contextFields(stage,fields)};
 const state={...card,opened:0,order:[key],originals:[key]};
 const next=submit(state,data,elapsed);
 return {...card,stage:next.stage,answers:next.answers};
}
function same(a,b){
 if(Object.is(a,b))return true;
 if(!a||!b||typeof a!=='object'||typeof b!=='object'||Array.isArray(a)!==Array.isArray(b))return false;
 return Object.keys(a).length===Object.keys(b).length&&Object.keys(a).every(k=>Object.hasOwn(b,k)&&same(a[k],b[k]));
}
export function verifyCard(card){
 ensure(card.version===schema&&card.stage==='done'&&Array.isArray(card.answers)&&card.answers.length===2);
 ensure(typeof card.id==='string'&&/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(card.id));
 let built={...begin(card.key,card.role),id:card.id};
 for(const item of card.answers)built=record(built,item.sheets,item,item.elapsed);
 ensure(same(built,card));
}
function differences(a,b){
 return a.ratings.flatMap((v,i)=>v!==b.ratings[i]?[i+1]:[]);
}
function flagsFor(card){
 const [first,last]=card.answers,flags=[];
 if(first.known!=='no')flags.push('known');
 if(last.defect!=='clear')flags.push('document');
 if(!last.coverage.every(Boolean))flags.push('coverage');
 if(card.answers.some(a=>a.elapsed<1000))flags.push('fast');
 if(card.answers.some(a=>a.confidence==='low'))flags.push('confidence');
 if(first.decision!==last.decision||differences(first,last).length)flags.push('change');
 if(last.ratings.includes('unknown')||last.decision==='unclear')flags.push('unclear');
 if(last.ratings.includes('edit')||last.decision==='edit')flags.push('repair');
 if(last.ratings.every(v=>v==='na'))flags.push('na');
 return flags;
}
export function compareCards(a,b){
 verifyCard(a);verifyCard(b);
 ensure(a.id!==b.id,'Нужны два разных сеанса');
 const x=a.answers[1],y=b.answers[1];
 ensure(a.key===b.key&&same(x.sheets,y.sheets),'Карточки заполнены по разным листам');
 const flags=new Set([...flagsFor(a),...flagsFor(b)]);
 if(a.role!=='architect'&&b.role!=='architect')flags.add('no_architect');
 if(x.decision!==y.decision)flags.add('decision');
 return {differences:differences(x,y),initial:differences(a.answers[0],b.answers[0]),
  flags:[...flags],admission:'manual',train:false};
}
