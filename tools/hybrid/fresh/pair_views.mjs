// Ответы респондента, имена вариантов и ключ входа сюда не передаются.
const line='#304848',paper='#fffefa';
function rect(x,y,w,h,fill,stroke=line,weight=40){
 return `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${fill}" stroke="${stroke}" stroke-width="${weight}"/>`;
}
function opening(c,base,colors){
 const [x,w,z,h,kind]=c,y=base-z-h;
 let result=rect(x-w/2,y,w,h,colors[kind]);
 if(kind==='window'&&w>=1200)result+=rect(x-25,y,50,h,line,'none');
 return result;
}
function elevation(c,variant,side,colors){
 const [w,d,pitch,rise]=c.size;
 const span=side%2?d:w,total=pitch*variant.rows.length/4;
 const dx=(Math.max(w,d)-span)/2;
 const roof=side%2?`<polygon points="0,${rise} ${span/2},0 ${span},${rise}" fill="${colors.wall}" stroke="${line}" stroke-width="42"/>`
  :rect(-140,0,span+280,rise,colors.roof);
 let face=roof+rect(0,rise,span,total,colors.wall);
 if(!side&&variant.zone){
  const [x,b,h]=variant.zone;
  face+=rect(x-b/2,rise+total-h,b,h,colors.accent,'none');
 }
 for(let i=side;i<variant.rows.length;i+=4){
  const base=rise+total-pitch*Math.floor(i/4);
  face+=variant.rows[i].map(cut=>opening(cut,base,colors)).join('');
 }
 return `<svg role="img" aria-label="Вид ${side+1}" viewBox="-300 -160 ${Math.max(w,d)+600} ${rise+total+380}"><g transform="translate(${dx},0)">${face}</g></svg>`;
}
export function sheet(c,option,colors){
 const views=[0,1,2,3].map(i=>elevation(c,c.variants[option],i,colors));
 return views[0]+'<div class="strip">'+views.slice(1).join('')+'</div>';
}
export function front(c,colors){
 return elevation(c,c,0,colors);
}
function floor(c,t,index){
 const [w,d]=c.size;
 const sides=[[0,d-t,0],[w-t,d,-90],[w,t,180],[t,0,90]];
 const gaps=sides.map(([a,b,angle],i)=>{
  const pieces=c.plan[index*4+i].map(([x,width,kind])=>{
   const y=kind==='window'?rect(x-width/2,t*.25,width,t*.5,'#71a9b5','none'):'';
   return rect(x-width/2,-1,width,t+2,paper,'none')+y;
  });
  return `<g transform="translate(${a} ${b}) rotate(${angle})">${pieces.join('')}</g>`;
 });
 return `<svg viewBox="-160 -160 ${w+320} ${d+320}" aria-label="Этаж ${index+1}" role="img">`+
  rect(0,0,w,d,line,'none')+rect(t,t,w-2*t,d-2*t,paper,'none')+gaps.join('')+'</svg>';
}
export function plans(c,t){
 return Array.from({length:c.plan.length/4},(_,i)=>
  `<figure>${floor(c,t,i)}<figcaption>Этаж ${i+1}</figcaption></figure>`).join('');
}
