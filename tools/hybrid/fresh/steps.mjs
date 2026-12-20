import {pointAt,project,solution} from './edit_steps.mjs';
import {geometry,sides} from './drawing.mjs';
import {capture,fetchPlan,realize} from './workshop_file.mjs';
import {elevation} from './paper.mjs';
const $=id=>document.getElementById(id);
const read=async path=>(await fetch(path,{cache:'no-store'})).json();
let projects,deck,inputs={},documentFile;
let budget=1;
const mm=x=>Math.round(x*1000);
function contour(w,top,bottom,color,dash){
 return `<rect x="${w.offset-w.width/2}" y="${-w.z-top}" width="${w.width}" height="${top-bottom}" fill="none" stroke="${color}" stroke-width="${dash?'.045':'.084'}" stroke-dasharray="${dash?'.15 .075':'none'}"/>`;
}
function drawings(input,info,result){
 const state=realize(input.rows,input.source.options,result.record);
 const model=geometry(state,info.hip);
 const svgs=Object.keys(sides).map(side=>{
  const span=Math.max(model.width,model.depth);
  const width=model.faces.find(r=>r.side===side).length;
  const frame=[-.45-(span-width)/2,-model.ridge-1.18,span+.9,model.ridge+2.2];
  const svg=elevation(model,side,{palette:'chalk'}).replace(/viewBox="[^"]+"/,
    `viewBox="${frame.join(' ')}" role="img" aria-label="${sides[side]}"`);
  const marks=result.marks.filter(w=>w.id[0]===side);
  const overlay=marks.filter(w=>w.aim!==null).map(w=>contour(w,w.high,w.low,w.hit?'#008266':'#c0582e',false)+
     contour(w,w.aim[1],w.aim[0],'#193444',true)).join('');
  return svg.replace('</svg>',overlay+'</svg>');
 });
 $('views').innerHTML=svgs.join('');
}
function action(cmd){
 const [side,floor]=[cmd.id[0],cmd.id.slice(1).split('.')[0]];
 const which={house:'Весь дом',floor:'Этаж '+floor,row:sides[side]+' · этаж '+floor,
  one:sides[side]+' · этаж '+floor+' · окно '+cmd.id.split('.')[1]};
 return `<li>${which[cmd.scope]}<br><b>${mm(cmd.low)} – ${mm(cmd.high)} мм</b></li>`;
}
function display(result,prefix){
 const {hits,best,last,record}=result;
 const marks=result.marks.filter(w=>w.hit!==null);
 $('count').value=hits+' из '+marks.length;
 $('chart').innerHTML=marks.map(w=>`<span style="background:${w.hit?'#008266':'#c0582e'}"></span>`).join('');
 $('summary').textContent=`Предел — ${last.hits} из ${marks.length}. Команд до него — ${last.changes.length}. `+
 (prefix?`За тот же бюджет достижимо ${best.hits}.`:'При смене бюджета набор команд может измениться целиком.');
 $('sheet').innerHTML=record.changes.length?'<ol>'+record.changes.map(action).join('')+'</ol>':'<p>Старт без правок</p>';
 $('bar').replaceChildren(...Array.from({length:last.changes.length+1},(_,i)=>{
  const button=document.createElement('button');
  button.textContent=i;
  button.setAttribute('aria-pressed',String(i===budget));
  button.onclick=()=>{budget=i;render()};
  return button;
 }));
}
function paint(){
 const key=$('key').value,info=projects[key],data=deck[key];
 const options={rule:$('rule').value,tol:+$('tol').value,step:+$('step').value,depth:+$('depth').value};
 const spec=project(data,options),prefix=$('history').value==='path';
 budget=Math.min(budget,pointAt(spec.points,Infinity).changes.length);
 const input=inputs[key+options.rule];
 const result=solution(input,data,spec,budget,prefix);
 documentFile=capture(input.source,input.rows,result.record);
 drawings(input,info,result);
 display(result,prefix);
 const notes={kit:'Круглые окна на фронтонах показаны по габариту. Двери условные.',
  skr:'По плану взяты ширины, по фасаду — вертикальные отметки. У N2.1 низ не совпадает с разрезом.',
  lev:'У всех окон этого проекта одинаковые отметки. Ширина и положение остаются на плане.'};
 $('explanation').textContent=notes[key]||notes.lev;
 $('origin').textContent=info.title+' · '+info.author+' ↗';
 $('origin').href=info.url;
}
function render(){
 try{paint();$('error').textContent='';$('save').disabled=false}
 catch(e){$('error').textContent=e.message;$('save').disabled=true}
}
function save(){
 const a=document.createElement('a');
 a.href=URL.createObjectURL(new Blob([JSON.stringify(documentFile,null,2)],{type:'application/json'}));
 a.download='facade-'+documentFile.key+'-'+budget+'.json';a.click();
 setTimeout(()=>URL.revokeObjectURL(a.href),2000);
}
async function start(){
 [projects,deck]=await Promise.all([read('workshop/projects.json'),read('edit-steps.json')]);
 for(const key of Object.keys(projects)){
  $('key').add(new Option(projects[key].title,key));
  for(const rule of ['fixed','proportional']){
   inputs[key+rule]=await fetchPlan(projects,key,{mode:'given',step:3,width:1.2,rule});
  }
 }
 const key=new URLSearchParams(location.search).get('house');
 if(Object.hasOwn(projects,key))$('key').value=key;
 $('controls').onchange=()=>{budget=1;render()};
 $('history').onchange=render;
 $('save').onclick=save;
 render();
 document.querySelector('main').hidden=false;
}
start().catch(e=>{$('error').textContent=e.message});
