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
         change:difference(first,last),repeat:repeat?difference(first,repeat):null};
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
 if(reviews.length<2)flags.push('single');
 if(!reviews.some(v=>v.role==='architect'))flags.push('no_architect');
 if(reviews.some(v=>v.disclosed||v.first.known!=='no'))flags.push('familiar');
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
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const read=name=>JSON.parse(readFileSync(name,'utf8'));
 const base='tmp/hybrid/fresh/viewer/';
 const deck=read(base+'screening.json'),documents=read(base+'documents.json');
 const result=analyze(process.argv.slice(2).map(read),deck);
 for(const row of result){
  const {title,family}=documents[row.key];
  Object.assign(row,{title,family});
 }
 console.log(JSON.stringify({version:deck.version,result},null,2));
}
