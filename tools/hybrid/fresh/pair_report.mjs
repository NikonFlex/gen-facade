// Офлайн. Хранить исходные файлы отдельно, роли берутся из назначений мест.
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {validate,canonical,PROTOCOL,order} from './assignment.mjs';

const range=n=>Array.from({length:n},(_,i)=>i);
const fraction=(n,d)=>d?n/d:null;
function check(states,hash,task){
 for(const prop of ['slot','id']){
  if(new Set(states.map(s=>s[prop])).size!==states.length)throw Error('Повтор места или сеанса');
 }
 if(!states.length||states.some(s=>!validate(s,hash)||s.task!==task||!s.id.startsWith('local-'))){
  throw Error('Проверьте назначение, версию и отсутствие демо');
 }
}
export function majority(pick){
 if(pick.length!==3||pick.includes('skip'))return 'missing';
 return [0,1,'tie'].find(x=>pick.filter(v=>v===x).length>=2)??'split';
}
export function compare(pairs){
 const valid=pairs.filter(p=>!p.includes('missing'));
 const signed=valid.filter(p=>p.every(Number.isInteger));
 const opposite=signed.filter(([a,b])=>a!==b).length;
 return {pairs:pairs.length,complete:valid.length,directed:signed.length,opposite,
         amongComplete:fraction(opposite,valid.length),amongDirected:fraction(opposite,signed.length)};
}
function mainVotes(states){
 return states.flatMap(s=>s.answers.filter(a=>a.trial.type==='main').map(a=>{
  const {index,color}=a.trial;
  const {pick,ok}=canonical(a.trial,a);
  const conflict=Number.isInteger(pick)&&!ok[pick]&&ok[1-pick];
  return {index,color,role:Math.floor(s.slot/6),slot:s.slot,pick,ok,conflict,elapsed:a.elapsed};
 }));
}
function trio(index,color,role,records){
 const votes=records.filter(a=>a.index===index&&a.color===color&&a.role===role);
 const pick=votes.map(v=>v.pick),verdict=majority(pick);
 const ok=[0,1].map(i=>votes.filter(v=>v.ok[i]).length);
 const valid=votes.filter(v=>v.pick!=='skip').length;
 const count=pick.filter((v,i)=>v===pick[(i+1)%3]).length;
 const conflicts=votes.filter(v=>v.conflict).length;
 const unconflicted=majority(votes.map(v=>v.conflict?'skip':v.pick));
 return {index,color,role,pick,verdict,valid,ok,conflicts,unconflicted,
         skip:pick.length-valid,absent:3-pick.length,agree:valid===3?count/3:null,
         both:votes.filter(v=>v.ok.every(Boolean)).length};
}
function summary(cells,field='verdict'){
 const get=(i,c,g)=>cells.find(x=>x.index===i&&x.color===c&&x.role===g)[field];
 const indices=[...new Set(cells.map(c=>c.index))];
 const groups=compare(indices.flatMap(i=>[0,1].map(c=>[get(i,c,0),get(i,c,1)])));
 const palette=[0,1].map(g=>compare(indices.map(i=>[get(i,0,g),get(i,1,g)])));
 return {groups,palette,conflicts:cells.reduce((n,c)=>n+c.conflicts,0)};
}
function controls(s){
 const rev=s.answers.find(v=>v.trial.type==='reverse');
 const base=s.answers.find(v=>v.trial.type==='main'&&v.trial.index===rev?.trial.index);
 const same=s.answers.find(v=>v.trial.type==='same');
 const matched=base&&rev&&base.pick!=='skip'&&rev.pick!=='skip';
 const a=matched&&canonical(base.trial,base),b=matched&&canonical(rev.trial,rev);
 return {slot:s.slot,repeat:matched?a.pick===b.pick:null,
         repeatOK:matched?a.ok.every((value,i)=>value===b.ok[i]):null,
         equal:!same||same.pick==='skip'?null:same.pick==='tie',
         equalOK:!same||same.pick==='skip'?null:same.left===same.right};
}
function status(states){
 return {incomplete:states.filter(s=>s.answers.length<order(s).length).map(s=>s.slot),
         exposed:states.filter(s=>s.prior).map(s=>s.slot),
         absentSlots:range(12).filter(i=>!states.some(s=>s.slot===i))};
}
export function report(states,hash){
 check(states,hash,'pairs');
 const votes=mainVotes(states);
 const cells=range(8).flatMap(i=>[0,1].flatMap(c=>[0,1].map(g=>trio(i,c,g,votes))));
 const byMode=[0,1].map(m=>summary(cells.filter(c=>c.index>>2===m)));
 return {protocol:PROTOCOL,hash,votes,cells,...status(states),checks:states.map(controls),...summary(cells),byMode,
  withoutConflicts:summary(cells,'unconflicted'),
  warning:'Разные участники в тройках. Расхождение палитр может быть связано с их составом.'};
}
export function entryResults(states,truth,deck){
 check(states,truth.sha256,'entry');
 return states.flatMap(s=>s.answers.map(a=>{
  const {index,show}=a.trial;
  const doors=deck.cases[index].plan[0].filter(c=>c[2]==='door').map(c=>c[0]);
  const correct=doors.indexOf(truth.entries[index]);
  if(doors.length!==2||correct===-1)throw Error('Нет однозначного ключа');
  return {slot:s.slot,role:Math.floor(s.slot/6),index,show,position:a.position,pick:a.pick,
          elapsed:a.elapsed,correct:a.pick==='skip'?null:a.pick===correct};
 }));
}
function main(){
 const base='tmp/hybrid/fresh/',read=name=>JSON.parse(readFileSync(name,'utf8'));
 const truth=read(base+'pair-key.json'),bytes=readFileSync(base+'viewer/pairs.json');
 if(createHash('sha256').update(bytes).digest('hex')!==truth.sha256)throw Error('Иная колода');
 const states=process.argv.slice(2).map(read);
 const result=states[0]?.task==='entry'?
  {hash:truth.sha256,...status(states),records:entryResults(states,truth,JSON.parse(bytes))}:report(states,truth.sha256);
 console.log(JSON.stringify(result,null,2));
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)main();
