// F22. Подписанные варианты и значения ползунка не являются оценками наблюдателей.
const $=id=>document.getElementById(id);
const fmt=(n,d=0)=>n.toLocaleString('ru-RU',{maximumFractionDigits:d});
const pairs=c=>c.layout.map(i=>`${i+1}–${i+2}`).join(' и ');
const n=$('penalty');
let data, example, setup;
const rect=(x,z,w,h,fill,edge='none',t=0)=>
 `<rect x="${x}" y="${z}" width="${w}" height="${h}" fill="${fill}" stroke="${edge}" stroke-width="${t}"/>`;
function opening([x,w,low,h,k],base){
 const y=base-low-h;
 let body=rect(x-w/2+26,y+26,w-52,h-52,k==='door'?'#90694b':'#c3dcdf','#304746',52);
 if(w>1300)body+=rect(x-25,y,50,h,'#304746');
 return body;
}
function draw(fields,small=false){
 const [w,,p,r]=data.size,top=small?0:r;
 const floor=top+p;
 let shape=rect(0,top,w,p,'#f1e5ce');
 if(!small){
  shape+=rect(-180,0,w+360,r,'#425856')+rect(-195,r-90,w+390,100,'#2d4341');
  shape+=rect(0,floor,w,p,'#f1e5ce')+rect(0,floor+p,w,120,'#787f75');
  shape+=example.rows[0].map(o=>opening(o,floor+p)).join('');
 }
 if($('paint').checked){
  for(const [a,b,c,d] of fields)shape+=rect(a,floor-d,c-a,d-b,'#ae5d43');
 }
 shape+=example.rows[4].map(o=>opening(o,floor)).join('');
 if($('dividers').checked)for(const x of setup.dividers){
  shape+=`<path d="M${x} ${top} v${p}" stroke="#122d2d" stroke-width="${small?80:47}" stroke-dasharray="160 140"/>`;
 }
 if(!small)example.rows[4].forEach(([x],i)=>{
  shape+=`<text x="${x}" y="${top-340}" text-anchor="middle" fill="#fff" font-size="435">${i+1}</text>`;
 });
 return `<svg role="img" aria-label="Схема стены" viewBox="-300 -110 ${w+600} ${small?p+220:floor+p+370}">${shape}</svg>`;
}
function compare(){
 const a=setup.panels.outer.metrics;
 $('pair').innerHTML=['outer','inner'].map((k,i)=>{
  const label=i?'Б · Пары в середине':'А · Пары по краям';
  return `<figure><figcaption>${label}</figcaption>${draw(setup.panels[k].fields)}</figure>`;
 }).join('');
 const x=a.momentX2/a.area/2,z=a.momentZ2/a.area/2;
 $('walls').hidden=!$('dividers').checked;
 $('metrics').innerHTML=`<span>Обшивка <b>${fmt(a.area/1e6,3)} м²</b></span>
  <span>Периметр с краями окон <b>${fmt(a.perimeter/1000,2)} м</b></span>
  <span>Центр от левого края и пола этажа <b>${fmt(x)} и ${fmt(z)} мм</b></span>`;
}
function row(item,best){
 const v=item.shift===0?'0':(item.shift>0?'+':'−')+fmt(Math.abs(item.shift),1);
 return `<tr class="${best?'best':''}"><td>${draw(item.fields,true)}${pairs(item)}</td>
  <td>${fmt(item.height)}</td><td>${item.walls}</td><td>${v}</td><td>${fmt(item.sum)}</td></tr>`;
}
function rank(){
 const penalty=Number(n.value);
 $('amount').value=fmt(penalty)+' мм';
 const order=setup.costs.map(c=>({...c,sum:c.height+c.walls*penalty})).sort((a,b)=>a.sum-b.sum);
 const best=order.filter(x=>x.sum===order[0].sum);
 const selected=setup.ranges.find(x=>penalty>=x.from&&penalty<=x.to);
 if(JSON.stringify(best.map(x=>x.layout))!==JSON.stringify(selected.best))throw Error('Не совпал расчёт');
 $('choice').textContent=(best.length===1?'Минимум для пар ':'Одинаковый минимум у вариантов ')+
  best.map(pairs).join(' / ')+'.';
 $('ranking').innerHTML=order.map(x=>row(x,x.sum===order[0].sum)).join('');
 [...$('ranges').children].forEach((el,i)=>el.setAttribute('aria-pressed',setup.ranges[i]===selected));
}
function redraw(){
 example=data.examples[$('height').value];
 setup=example.cases[$('room').value];
 compare();
 $('ranges').replaceChildren(...setup.ranges.map(r=>{
  const button=document.createElement('button');
  button.textContent=(r.from===r.to?r.from:r.from+'–'+r.to)+' мм';
  button.onclick=()=>{n.value=Math.floor((r.from+r.to)/2);rank()};
  return button;
 }));
 rank();
}
async function start(){
 const response=await fetch('grouping.json',{cache:'no-store'});
 if(!response.ok)throw Error('Нет данных');
 data=await response.json();
 for(const id of ['height','room','paint','dividers'])$(id).onchange=redraw;
 n.oninput=rank;
 redraw();
}
start().catch(e=>{$('error').textContent=e.message});
