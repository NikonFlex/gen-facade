// Plan XY points into the plot. Screen Y goes toward the street like the garden's Z axis.
export function siteSvg({plan,geometry:h,garden,neighbours},garage=null){
 const {ring,zones,beds,route,items}=plan;
 const others=neighbours.map(({bounds:[x,y,u,v]})=>[x,-v,u,-y]);
 const xs=ring.map(p=>p[0]),ys=ring.map(p=>p[1]);
 const x=Math.min(...xs)-2,y=Math.min(...ys,...others.map(b=>b[1]))-2;
 const w=Math.max(...xs,...others.map(b=>b[2]))+2-x,d=Math.max(...ys)+3-y;
 const rect=([a,b,c,e],color,edge='none')=>'<rect x="'+a+'" y="'+b+'" width="'+(c-a)+'" height="'+(e-b)+'" fill="'+color+'" stroke="'+edge+'"/>';
 const polygon=(pts,color)=>'<polygon points="'+pts.join(' ')+'" fill="'+color+'" stroke="#314e46"/>';
 const label=([a,b,c,e],s,color='#233f38')=>'<text x="'+(a+c)/2+'" y="'+((b+e)/2+.2)+'" fill="'+color+'">'+s+'</text>';
 const parts=[polygon(ring,'#e1ead6'),...beds.map(r=>rect(r,'#b1c6a5'))];
 for(const [name,r] of Object.entries(zones))if(name!=='house')parts.push(rect(r,name==='retreat'?'#d9b795':'#ddcebb'));
 parts.push('<polyline points="'+route.join(' ')+'" stroke="#d7c6ae" stroke-width="1.1" stroke-linejoin="round" fill="none"/>');
 parts.push(...items.map(p=>'<circle cx="'+p.x+'" cy="'+p.z+'" r="'+(.43*p.s)+'" fill="#70936d"/>'));
 parts.push(polygon(h.pts.map(([a,b])=>[a,-b]),'#23574f'));
 if(garage){
  const [a,z,b,v]=garage.bounds,side=garage.side===1?b:a;
  parts.push(rect(garage.bounds,"#d39861","#854d2c"),rect([a+.23,v-.12,b-.23,v],"#fff"),rect([side-.08,4.05,side+.08,4.95],"#fff"));
 }
 parts.push(label(zones.parking,garage?"Гараж":"Авто"),label(zones.retreat,'Отдых'),label([0,0,h.c.width,-2],'Дом','#fff'));
 others.forEach((b,i)=>parts.push(rect(b,'#d7dcde','#94a1a8'),label(b,'Сосед '+neighbours[i].id)));
 parts.push(label([x,d+y-2.6,x+w,d+y],'Улица · участок '+Math.round(garden.area)+' м²'));
 return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+[x,y,w,d].join(' ')+'" font-family="sans-serif" font-size=".76" text-anchor="middle" stroke-width=".08">'+parts.join('')+'</svg>';
}
