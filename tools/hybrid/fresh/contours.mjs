// F30. Внутреннюю и наружную линии листа сравниваем с одной и той же проекцией.
const $=id=>document.getElementById(id);
let resources,fixed=true,threshold='50';
const tags=item=>Object.values(item.sides).reduce((a,r)=>({...a,...r.marks}),{});
const point=v=>v.toFixed(3).replace('.',',');
function polygon([x,z,a,b],colour,fill,style){
 return `<rect x="${x}" y="${-b}" width="${a-x}" height="${b-z}" fill="${fill}" stroke="${colour}"
   stroke-width="2.4" vector-effect="non-scaling-stroke" stroke-dasharray="${style}"/>`;
}
function picture(row,hypothesis){
 const [x,z,a,b]=row.block;
 const frame=name=>row.block.map((v,i)=>v+row[name].edges[i]);
 const predicted=hypothesis?[x,900,a,2100]:[x,z,a,b];
 const u=(x+a)/2-1350;
 const parts=[polygon(predicted,'#284b64','#dbe7eb','none'),polygon(frame('outer'),'#a44f2d','none','none'),
              polygon(frame('inner'),'#176456','none','6 3')];
 return `<svg width="100%" viewBox="${u} -2820 2700 2960" role="img" aria-label="Совмещение трёх прямоугольников">
 <path stroke="#adbbb4" stroke-width="8" d="M${u} 0h2700"/>${parts.join('')}</svg>`;
}
function count(id,key){
 const n=Object.values(resources).reduce((a,d)=>a+d.summary[key]['at'+threshold],0);
 $(id).dataset.count=String(n);
 $(id).textContent=n+' из 15';
}
function display(){
 const project=$('sample').dataset.project;
 const row=tags(resources[project])[$('sample').value];
 const can=row.kind==='window',active=can&&fixed;
 $('fixed').disabled=!can;
 for(const id of ['actual','fixed'])$(id).setAttribute('aria-pressed',String((id==='fixed')===active));
 $('compare').innerHTML=picture(row,active);
 $('basis').textContent=active?'Отметки 900 и 2100 мм при ширине блока':'Габарит блока по ведомости';
 const name=k=>(active?'fixed_':'')+k;
 for(const k of ['outer','inner']){
  $(k).textContent=point(row[name(k)].iou);
  const dw=Math.round(row[k].width);
  $(k+'Width').textContent=(dw>0?'+':'−')+Math.abs(dw)+' мм';
 }
 $('compare-note').textContent=can?'Меняются только нижняя и верхняя отметки на схеме. Объём выше остаётся по ведомости.':
  'Для двери показаны линии двух стоек и верха. Граница снизу взята по концам стоек. Двери в общий счёт окон не входят.';
 $('results').hidden=!can;
 count('outside',name('outer'));count('inside',name('inner'));
}
export function compare(key,mark){
 if(!resources)return;
 const menu=$('sample');
 if(menu.dataset.project!==key){
  menu.dataset.project=key;
  menu.replaceChildren(...Object.keys(tags(resources[key])).sort().map(v=>new Option(v,v)));
 }
 menu.value=mark;display();
}
export async function connect(onSelect){
 const check=await fetch('facade-check.json');
 if(!check.ok)throw Error('Не найдена сверка листа 04');
 resources=await check.json();
 $('sample').onchange=()=>onSelect($('sample').value);
 $('threshold').onchange=()=>{threshold=$('threshold').value;display()};
 for(const id of ['actual','fixed'])$(id).onclick=()=>{fixed=id==='fixed';display()};
}
