import {createHash} from 'node:crypto';
import {isDeepStrictEqual} from 'node:util';
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {validate} from './panel.mjs';

function difference(a,b){
 return {groups:a.ratings.flatMap((v,i)=>v===b.ratings[i]?[]:[i+1]),
         decision:a.decision!==b.decision,confidence:a.confidence!==b.confidence};
}
function summary(answer){
 const {decision,ratings,confidence,elapsed,known,seen,defect}=answer;
 return {decision,ratings,confidence,elapsed,known,seen,defect};
}
function review(state,key){
 const [first,repeat]=state.answers.filter(a=>a.key===key&&a.stage==='blind');
 const last=state.answers.find(a=>a.key===key&&a.stage==='sheets');
 return {role:state.role,disclosed:state.disclosed,first:summary(first),sheets:summary(last),
         change:difference(first,last),repeatAnswer:repeat?summary(repeat):null,
         repeat:repeat?difference(first,repeat):null};
}
function pairs(reviews){
 const result=[];
 for(const [i,a] of reviews.entries()){
  for(const [j,b] of reviews.entries()){
   if(j<=i)continue;
   result.push({a:i,b:j,first:{...difference(a.first,b.first),sameRole:a.role===b.role},
                sheets:difference(a.sheets,b.sheets),defect:a.sheets.defect!==b.sheets.defect});
  }
 }
 return result;
}
function issues(reviews,comparisons){
 const flags=[];
 const shows=reviews.flatMap(v=>[v.first,v.repeatAnswer,v.sheets]).filter(Boolean);
 if(shows.some(x=>x.confidence==='low'))flags.push('low_confidence');
 if(shows.some(x=>x.elapsed<1000))flags.push('fast');
 if(shows.some(x=>x.elapsed===0))flags.push('no_elapsed');
 if(reviews.some(v=>v.change.decision||v.change.groups.length))flags.push('changed');
 if(reviews.length<2)flags.push('single');
 if(!reviews.some(v=>v.role==='architect'))flags.push('no_architect');
 if(reviews.some(v=>v.disclosed)||shows.some(v=>v.known&&v.known!=='no'))flags.push('familiar');
 if(reviews.some(v=>v.sheets.seen!=='yes'||v.sheets.defect!=='clear'))flags.push('document');
 if(reviews.some(v=>v.sheets.decision!=='keep'||v.sheets.ratings.includes('edit')))flags.push('design');
 if(reviews.some(v=>v.sheets.ratings.includes('unknown')))flags.push('incomplete');
 if(reviews.some(v=>v.repeat&&(v.repeat.groups.length||v.repeat.decision)))flags.push('repeat');
 if(comparisons.some(v=>v.sheets.groups.length||v.sheets.decision))flags.push('disagree');
 return flags;
}
export function analyze(states,deck){
 if(!states.length||new Set(states.map(s=>s.id)).size!==states.length)throw Error('Пустой набор или повтор сеанса');
 if(!states.every(s=>validate(s,deck)&&s.stage==='done'))throw Error('Проверьте версию и полноту ответов');
 return Object.keys(deck.cards).map(key=>{
  const reviews=states.map(state=>review(state,key)),comparisons=pairs(reviews);
  return {key,reviews,pairs:comparisons,flags:issues(reviews,comparisons),admission:'manual'};
 });
}
const hash=x=>createHash('sha256').update(x).digest('hex');
function verify(buffers,register){
 if(register.edition!=='gf783-observation-v1')throw Error('Неизвестный формат наблюдений');
 for(const [key,item] of Object.entries(register.projects)){
  const content=buffers.passports[key];
  if(hash(content)!==item.version)throw Error('Изменились данные измерений');
  const passport=JSON.parse(content);
  if(passport.edition!==register.edition||passport.project!==key||
     !['family','screen','scope','train','sha256'].every(k=>isDeepStrictEqual(passport[k],item[k])))
   throw Error('Несогласованный паспорт');
 }
}
export function bound(states,buffers,register){
 verify(buffers,register);
 if(hash(buffers.deck)!==register.deck||hash(buffers.docs)!==register.docs)
  throw Error('Колода и источники не совпадают с паспортами');
 const deck=JSON.parse(buffers.deck),documents=JSON.parse(buffers.docs);
 const result=analyze(states,deck);
 for(const row of result){
  const found=Object.entries(register.projects).filter(([,v])=>v.screen===row.key);
  if(found.length!==1)throw Error('Карточка должна иметь ровно один паспорт');
  const [[project,item]]=found;
  const {title,family,hashes}=documents[row.key];
  if(item.family!==family||!isDeepStrictEqual(hashes,item.sha256)||item.train!==false||
     item.scope!=='technical_only'||!/^[a-f0-9]{64}$/.test(item.version))
   throw Error('Проверьте документ, семью и назначение набора');
  Object.assign(row,{title,family,project,observation:item.version,train:false});
 }
 return {version:deck.version,result,familiesReviewed:new Set(result.map(r=>r.family)).size,
         outsideDeck:Object.keys(register.projects).filter(k=>!register.projects[k].screen)};
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const read=name=>JSON.parse(readFileSync(name,'utf8'));
 const base='tmp/hybrid/fresh/viewer/';
 const buffers={deck:readFileSync(base+'screening.json'),docs:readFileSync(base+'documents.json')};
 const register=read('docs/hybrid/passports.json');
 buffers.passports={};
 for(const k of Object.keys(register.projects)){
  if(!/^[a-z0-9-]+$/.test(k))throw Error('Неверный код проекта');
  buffers.passports[k]=readFileSync('tmp/hybrid/fresh/passports/'+k+'.json');
 }
 const report=bound(process.argv.slice(2).map(read),buffers,register);
 console.log(JSON.stringify(report,null,2));
}
