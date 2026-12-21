import test from 'node:test';
import assert from 'node:assert/strict';
import {schedule,valid,report} from '../tools/hybrid/fresh/arch35/blind/survey.mjs';

const rows=Array.from({length:48},(_,i)=>{
 const style=1+Math.floor(i/2),id='h'+String(i+1).padStart(2,'0');
 return {id,style,label:'Профиль '+style,floors:i%2+1,image:'images/'+id+'.webp',hash:String(i).padStart(64,'0')};
});

test('3.5 · тест узнаваемости сбалансирован и не зависит от названий или порядка файла',()=>{
 const qs=schedule(rows);
 assert.equal(qs.length,24);
 assert.equal(new Set(qs.map(q=>q.style)).size,24);
 assert.equal(qs.filter(q=>q.floors===1).length,12);
 const groups=new Map(),positions=[0,0,0,0];
 for(const q of qs){
  assert.equal(q.options.length,4);
  assert.equal(new Set(q.options).size,4);
  const k=q.options.indexOf(q.style);
  assert.ok(k>=0);
  positions[k]++;
  const key=[...q.options].sort().join();
  groups.set(key,(groups.get(key)??0)+q.floors);
 }
 assert.equal(groups.size,6);
 assert.ok([...groups.values()].every(sum=>sum===6));
 assert.deepEqual(positions,[6,6,6,6]);
 const other=schedule([...rows].reverse().map(r=>({...r,label:r.label+'!'})));
 assert.deepEqual(other,qs);
 assert.throws(()=>schedule(rows.slice(1)));
 assert.throws(()=>schedule([rows[1],...rows.slice(1)]));
});

test('3.5 · «Не узнаю» учитывается отдельно, частичные и чужие ответы не выгружаются',()=>{
 const qs=schedule(rows).map(q=>({...q,imageHash:'a'.repeat(64)}));
 const answers=qs.map(q=>q.style);
 answers[0]=null;
 answers[1]=qs[1].options.find(v=>v!==qs[1].style);
 assert.equal(valid(qs,answers.slice(0,4)),true);
 assert.equal(valid(qs,[99]),false);
 assert.equal(valid(qs,[...answers,null]),false);
 assert.throws(()=>report(qs,answers.slice(0,23)));
 assert.throws(()=>report(qs,[99,...answers.slice(1)]));
 const result=report(qs,answers);
 assert.equal(result.matches,22);
 assert.equal(result.unknown,1);
 assert.equal(result.answers[0].choice,null);
 assert.equal(result.answers[1].id,qs[1].id);
 assert.equal(result.answers[1].hash,qs[1].hash);
 assert.equal(result.answers[1].imageHash,qs[1].imageHash);
});
