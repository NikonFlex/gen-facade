const {rows,answers,solution}=await (await fetch('questions.json')).json();
const $=id=>document.getElementById(id);
const names={uniform:'Единый формат',tall_0:'Высокие окна внизу',tall_1:'Высокие окна наверху',band:'Узкий пояс внизу',high_S:'Верхний пояс на юге',high_N:'Верхний пояс на севере',high_E:'Верхний пояс на востоке',high_W:'Верхний пояс на западе'};
const sides={S:'Юг',E:'Восток',N:'Север',W:'Запад'};
const keys=Object.keys(answers),variants=Object.values(answers);
const known=new Set(),target=$('target');
const points=rows.flatMap(r=>r.windows.map(w=>({...w,side:r.side,level:r.level})));
keys.forEach((k,i)=>target.add(new Option('Задача '+(i+1),i)));
const value=i=>variants[+target.value][i];
const equal=(a,b)=>a[0]===b[0]&&a[1]===b[1];
const possible=()=>variants.map((v,i)=>i).filter(i=>[...known].every(j=>equal(value(j),variants[i][j])));
function farthest(choices){
 let result={a:choices[0],b:choices[0],delta:0};
 for(const a of choices)for(const b of choices){
  const delta=variants[a].reduce((d,v,j)=>d+Math.abs(v[0]-variants[b][j][0])+Math.abs(v[1]-variants[b][j][1]),0);
  if(delta>result.delta)result={a,b,delta};
 }
 return result;
}
function question(){
 let node=solution.tree;
 while(node.index!==undefined&&known.has(node.index)){
  node=node.paths.find(p=>equal(p.value,value(node.index))).next;
 }
 return node.index;
}
function tag(i){
 const p=points[i];
 return sides[p.side]+' · этаж '+(p.level+1)+' · ось '+p.offset.toLocaleString('ru-RU',{maximumFractionDigits:2})+' м';
}
function windowPair(i,r,a,b){
 const p=points[i],left=p.offset-p.width/2;
 const usual=variants[a][i],other=variants[b][i];
 const fixed=known.has(i),same=equal(usual,other);
 function shape(pair,fill,stroke,dash=''){
  return '<rect x="'+left+'" y="'+pair[0]+'" width="'+p.width+'" height="'+(pair[1]-pair[0])+'" fill="'+fill+'" stroke="'+stroke+'" stroke-width=".046" stroke-dasharray="'+dash+'"/>';
 }
 const first=shape(usual,fixed?'#133d47':same?'#aecec6':'#b7e5d7','#167667');
 const second=same?'':shape(other,'#ffb47680','#b5430b','.135 .08');
 const touch='<rect class="touch" fill="transparent" x="'+(left-.11)+'" width="'+(p.width+.22)+'" height="'+r.pitch+'"/>';
 return '<g role="button" aria-pressed="'+fixed+'" aria-label="'+tag(i)+'" data-q="'+i+'" tabindex="0"><title>'+tag(i)+'</title>'+first+second+touch+'</g>';
}
function elevation(r,a,b){
 const frame='<rect width="'+r.length+'" height="'+r.pitch+'" fill="#f3f4ee" stroke="#79918e" stroke-width=".035"/>';
 const doors=r.doors.map(d=>'<rect x="'+(d.offset-d.width/2)+'" width="'+d.width+'" height="2.1" fill="#9ea8ab"/>');
 const gaps=points.flatMap((w,i)=>w.side===r.side&&w.level===r.level?[windowPair(i,r,a,b)]:[]);
 return '<g transform="translate(0 '+r.pitch*r.level+')">'+[frame,...doors,...gaps].join('')+'</g>';
}
function toggle(i){
 if(known.has(i))known.delete(i);else known.add(i);
 draw();
}
function draw(){
 const choices=possible(),{a,b,delta}=farthest(choices);
 $('count').textContent='Ответов '+known.size+' · подходит '+choices.length+' из '+keys.length;
 $('one').textContent=names[keys[a]];
 $('two').textContent=names[keys[b]];
 $('two').style.display=a===b?'none':'inline-flex';
 $('step').disabled=choices.length===1;
 $('reset').disabled=!known.size;
 $('elevations').innerHTML=Object.entries(sides).map(([id,title])=>{
  const parts=rows.filter(r=>r.side===id);
  const x=(10.8-parts[0].length)/2;
  const svg='<svg viewBox="0 0 10.8 6.1" aria-label="'+title+'"><g transform="translate('+x+' 5.85) scale(1 -1)">'+parts.map(r=>elevation(r,a,b)).join('')+'</g></svg>';
  return '<figure><figcaption>'+title+'<span>'+parts[0].length+' м</span></figcaption>'+svg+'</figure>';
 }).join('');
 const log=$('log');log.replaceChildren();
 for(const i of known){
  const button=document.createElement('button');
  button.textContent=tag(i)+' · '+value(i).map(v=>Math.round(v*1000)).join('–')+' мм ×';
  button.onclick=()=>toggle(i);log.append(button);
 }
 const limit=delta*1000/(4*(points.length-known.size));
 $('note').textContent=a===b?'Осталось одно совместимое решение.':('Нижняя граница ошибки в худшем случае по оставшимся окнам — '+limit.toFixed(1)+' мм.');
}
$('elevations').onclick=e=>{const el=e.target.closest('[data-q]');if(el)toggle(+el.dataset.q)};
$('elevations').onkeydown=e=>{
 if(!['Enter',' '].includes(e.key))return;
 e.preventDefault();const i=e.target.dataset.q;toggle(+i);document.querySelector('[data-q="'+i+'"]').focus();
};
$('step').onclick=()=>toggle(question());
$('reset').onclick=target.onchange=()=>{known.clear();draw()};
draw();
