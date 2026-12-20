// Рис. 10, оси схемы в шагах, прямоугольники привязки в исходных пикселях.
export function blocks(data){
 const cells=[];
 for(const side of ['top','bottom','left','right']){
  const horizontal=['top','bottom'].includes(side);
  const {axes,types}=data.plan[side];
  if(axes.length!==types.length+1||types.length!==(horizontal?18:3))
   throw Error('Несогласованный размер сетки');
  types.forEach((type,i)=>{
   const a=axes[i],span=axes[i+1]-a;
   if(span<=0||!['panel','gap','unknown'].includes(type))throw Error('Неизвестный участок');
   const pos=horizontal?[i+.5,side==='top'?3:0]:[side==='left'?0:18,2.5-i];
   const rect=horizontal?[a,side==='top'?10:197,span,20]:[side==='left'?126:1256,a,20,span];
   cells.push({id:side+i,side,i,type,horizontal,pos,rect});
  });
 }
 return cells;
}
export function metric(d,key){
 const step={none:1,standard:d.scales.default_step,nominal:Math.sqrt(d.scales.nominal/54)}[key];
 if(!(step>0))throw Error('Масштаб');
 return {step,x:18*step,y:3*step,z:d.relative_clear_height*step,
  area:54*step*step,unit:key==='none'?'шага':'м'};
}
