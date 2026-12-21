import library from '../synth/library.json' with {type:'json'};

export function roofInput(input,style,seed){
 const c=structuredClone(input);
 delete c.gableForm;
 const modern=[1,2,3,20].includes(style);
 if(c.plan!=='bar'){
  c.roof=modern?(style===3?'shed':'flat'):'hip';
  if(c.roof==='hip')c.gableForm='compound';
 }else if(modern)c.roof='flat';
 else c.roof=[13,16,22].includes(style)?'hip':'gable';
 const pitch=modern?8:[4,7,10,19].includes(style)?35:24+(seed%3)*3;
 const run=c.roof==='shed'?c.depth:c.width*(c.gableForm==='compound'?.2:.5);
 c.rise=c.roof==='flat'?.4:+Math.min(4,run*Math.tan(pitch*Math.PI/180)).toFixed(3);
 c.fold=0;
 c.ridgeAt=.5;
 const trim=c.roof==='flat'?[127,128]:[109,111,116,117,118,119,120];
 if(c.roof==='gable')trim.push(110,112,113);
 c.decor.items=[...new Set([...trim,...c.decor.items.filter(id=>id<109||id>132)])];
 return c;
}

export function roofReport(h){
 const {c}=h,compound=c.gableForm==='compound';
 if(c.plan!=='bar'&&c.roof==='gable')throw Error('Общий конёк над вырезом');
 if(c.roof==='gable'&&c.width>c.depth)throw Error('Карнизы на коротких стенах');
 const label=compound?'Составная вальмовая':library.roofs[c.roof];
 const reason=compound?'Скаты повторяют границу крыльев. Линии ендов выделены цветом.':
  c.roof==='flat'?'Горизонтальное покрытие следует контуру дома.':
  c.roof==='shed'?'Единый скат по глубине дома. Низ со стороны входа.':
  c.roof==='gable'?'Конёк вдоль глубины дома. Карнизы по длинным сторонам.':'Скаты опираются на все четыре стены.';
 const angles=h.planes.map(([a,b])=>Math.atan(Math.hypot(a,b))*180/Math.PI);
 return {label,angles,valleys:h.roofForm?.valleys?.length??0,explanation:label+' кровля. '+reason};
}

const height=([a,b,k],[x,y])=>a*x+b*y+k;
function trim(ring,plane,other){
 const gap=p=>height(other,p)-height(plane,p);
 return ring.flatMap((p,i)=>{
  const q=ring[(i+1)%ring.length],u=gap(p),v=gap(q);
  const pts=u>=0?[p]:[];
  if(u*v<0)pts.push(p.map((a,j)=>a+(q[j]-a)*u/(u-v)));
  return pts;
 });
}
function faces(h){
 if(h.roofForm?.triangles)return h.roofForm.triangles.map(tri=>{
  const ring=tri.map(([x,,z])=>[x,-z]);
  const plane=h.planes.find(a=>ring.every((p,i)=>Math.abs(height(a,p)-tri[i][1])<1e-6));
  if(!plane)throw Error('Не найдена плоскость кровли');
  return {plane,ring};
 });
 return h.planes.map(plane=>({plane,ring:h.planes.reduce((pts,b)=>trim(pts,plane,b),h.pts)}));
}
const paths=(pts,color,width)=>'<polyline points="'+pts.join(' ')+'" fill="none" stroke="'+color+'" stroke-width="'+width+'"/>';
function drawing(h){
 const edges=new Map(),paint=[],lines=[];
 for(const {ring,plane} of faces(h)){
  const [a,b]=plane,l=65+14*(a+.6*b)/(Math.hypot(a,b)||1),fill='hsl(165,18%,'+l+'%)';
  paint.push('<polygon points="'+ring.join(' ')+'" fill="'+fill+'" stroke="'+fill+'" stroke-width=".023"/>');
  for(const [i,p] of ring.entries()){
   const q=ring[(i+1)%ring.length];
   const k=[p,q].map(t=>t.map(x=>Math.round(x*1e6)).join(',')).sort().join('/');
   if(edges.has(k)&&edges.get(k)!==plane)lines.push(paths([p,q],'#33524f',.046));
   edges.set(k,plane);
  }
 }
 for(const v of h.roofForm?.valleys??[])lines.push(paths(v.map(([x,,z])=>[x,-z]),'#b54d29',.09));
 return paint.join('')+lines.join('')+paths([...h.pts,h.pts[0]],'#243a38',.105);
}
export function roofSvg(h,report=roofReport(h)){
 const {width:w,depth:d}=h.c,{label,angles}=report;
 return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="-1 -1.35 ${w+2} ${d+2.9}" font-family="sans-serif" text-anchor="middle" fill="#263e3a">
 <text x="${w/2}" y="-.55" font-size=".42">Вход · ${w} м</text>
 ${drawing(h)}
 <text x="${w/2}" y="${d+.92}" font-size=".42">${label} · ${report.pitchText??angles[0].toFixed(1)}° · ${d} м в глубину</text></svg>`;
}
