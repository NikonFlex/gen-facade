export function garage({parking,link},enabled){
 if(!enabled)return null;
 const [x,z,r,b]=parking,[a,y,u,v]=link;
 const side=Math.abs(a-r)<1e-6?1:Math.abs(u-x)<1e-6?-1:0;
 if(!side||Math.abs(r-x-3.4)>1e-6||Math.abs(z-3.35)>1e-6||b!==9||y!==4||v!==5)
  throw Error('Нет подхода к гаражу');
 return {bounds:[x+.04,z+.05,r-.04,b-.1],side,gate:2.86,door:.9,height:2.72};
}

// A detached garage belongs to the site, outside the wall vocabulary of the house.
export function garage35(T,mount,home,zones){
 const g=garage(zones,home.c.seed%4===0);
 if(!g)return;
 const box=(color,p,d)=>solid(T,mount,color)(p,d);
 const iron='#364141',linen='#e6dfce',timber='#946040',window='#304451';
 const [x,z,r,b]=g.bounds,w=r-x,d=b-z,h=g.height-.16;
 mount.name='garage35';
 const mid=(b+z-zones.parking[1]-zones.parking[3])/2;
 const front=mid+d/2,back=mid-d/2;
 const wall=home.colors?.main??linen;
 box(wall,[0,h/2,back+.06],[w,h,.12]);
 for(const s of [-1,1]){
  const u=s*(w/2-.06);
  if(s!==g.side)box(wall,[u,h/2,mid],[.12,h,d]);
  else{
   const center=4.5-(zones.parking[1]+zones.parking[3])/2;
   for(const [a,b] of [[back,center-g.door/2],[center+g.door/2,front]])
    box(wall,[u,h/2,(a+b)/2],[.12,h,b-a]);
   box(wall,[u,(h+2.1)/2,center],[.12,h-2.1,g.door]);
   box(timber,[u,1.05,center],[.09,2.1,g.door]);
   box(window,[u+s*.05,1.47,center],[.03,.68,.67]);
  }
  box(wall,[s*(w+g.gate)/4,h/2,front-.06],[(w-g.gate)/2,h,.12]);
 }
 box(wall,[0,(h+2.24)/2,front-.06],[g.gate,h-2.24,.12]);
 for(let i=0;i<8;i++)box(i===6?window:timber,[0,.14+i*.28,front-.06],[g.gate,.274,.08]);
 box(iron,[0,h+.08,mid],[w+.06,.16,d+.06]);
}

export function studioGarage(html){
 const token='else renderCar(T,mount);';
 if(html.split(token).length!==2||!html.includes('function solid(T,group,color)'))
  throw Error('Несовместимая студия');
 return html.replace('function yardZones(',garage+'\n'+garage35+'\nfunction yardZones(')
  .replace(token,'else {renderCar(T,mount);garage35(T,mount,home,zones);}');
}
