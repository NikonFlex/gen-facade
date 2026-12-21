// Локальные размеры в метрах. У растительности и камней размер задан по диаметру.
const yardFinishes={
 timber:'#946040',iron:'#364141',linen:'#fff3da',water:'#549f9e',
 foliage:'#558149',flower:'#ef9684',slate:'#747575',clay:'#c46e43',
 glass:'#a6dad7',soil:'#573a2c',paint:'#e3e3da',window:'#304451',
};
function workshop(T,group){
 function place(shape,color,at,size){
  const pane=color===yardFinishes.glass;
  const mat=new T.MeshStandardMaterial({color,transparent:pane,opacity:pane ? .36 : 1,depthWrite:!pane});
  const mesh=new T.Mesh(shape,mat);
  mesh.position.set(...at);
  mesh.scale.set(...size);
  mesh.castShadow=!pane;
  mesh.receiveShadow=true;
  group.add(mesh);
 }
 const box=(...args)=>place(new T.BoxGeometry(1,1,1),...args);
 const oval=(...args)=>place(new T.SphereGeometry(.5,12,8),...args);
 return {box,oval,...yardFinishes};
}

function bench({box},x,z,color){
 for(const sign of [-1,1])box(color,[x+sign*.71,.2,z],[.14,.4,.52]);
 for(const dz of [-.2,0,.2])box(color,[x,.45,z+dz],[1.94,.1,.16]);
}
function planter({oval,box,clay,foliage},x,z,bloom){
 box(clay,[x,.24,z],[.56,.48,.56]);
 oval(foliage,[x,.65,z],[.83,.63,.83]);
 for(const d of [-.24,0,.24])oval(bloom,[x+d,.91,z+(d ? .08 : -.14)],[.24,.21,.23]);
}
function nordic(k,s){
 const {box,oval,iron,clay,slate}=k;
 for(const z of [-1.12,1.12])bench(k,0,z,s.deck);
 oval(iron,[0,.25,0],[1.12,.5,1.12]);
 oval(clay,[0,.49,0],[.7,.1,.7]);
 for(const side of [-1,1]){
  oval(slate,[side*2.15,.32,-.35],[1.05,.62,1.25]);
  box(iron,[side*2.15,.38,.84],[.3,.76,.3]);
  box(k.linen,[side*2.15,.9,.84],[.26,.28,.26]);
 }
}
function modern(k,s){
 const {box,linen,water}=k;
 box(s.path,[1.32,.19,0],[2.43,.38,3.38]);
 box(water,[1.32,.39,0],[2.18,.03,3.13]);
 for(const x of [-2.1,-.9]){
  box(s.accent,[x,.17,0],[.88,.34,2.38]);
  box(linen,[x,.4,0],[.82,.12,2.28]);
  box(s.deck,[x,.55,-.77],[.7,.18,.45]);
 }
}
function english(k,s){
 const {box,oval,linen,flower}=k;
 bench(k,0,-.8,linen);
 for(const side of [-1,1]){
  planter(k,side*1.95,.7,flower);
  for(const z of [-1.28,-.35])box(linen,[side*1.22,1.12,z],[.13,2.24,.13]);
  for(let i=0;i<5;i++){
   const x=side*1.22,y=.34+i*.43;
   box(linen,[x,y,-.8],[.08,.1,1.03]);
   oval(k.foliage,[x,y,-.7],[.52,.62,.56]);
   oval(flower,[x,y,-.43],[.24,.25,.24]);
  }
 }
 for(const z of [-1.32,-.98,-.64,-.3])box(s.accent,[0,2.3,z],[3.07,.15,.13]);
 oval(s.path,[0,.1,.95],[1.16,.2,1.16]);
 oval(k.slate,[0,.54,.95],[.34,.9,.34]);
 oval(linen,[0,1,.95],[1.07,.26,1.07]);
 oval(k.water,[0,1.11,.95],[.85,.08,.85]);
}
function japanese(k,s){
 const {oval,box,slate}=k;
 oval(k.water,[-.5,.045,.18],[4.42,.09,2.98]);
 for(const x of [-.93,-.33])box(s.deck,[x,.16,.12],[.1,.28,3.44]);
 for(let i=-5;i<=5;i++)box(k.clay,[-.63,.37,i*.3+.12],[1.03,.14,.27]);
 for(const [x,z,r] of [[-2,-.8,.66],[-2.2,.7,.5],[1.13,1.05,.58],[1.73,.65,.38]])
  oval(slate,[x,r*.55,z],[r*2,r*1.1,r*1.6]);
 box(slate,[2,.51,-.71],[.29,1.02,.29]);
 box(k.linen,[2,1.25,-.71],[.54,.48,.54]);
 for(let i=0;i<4;i++)box(slate,[2,1.56+i*.13,-.71],[1-i*.23,.14,1-i*.23]);
}
function mediterranean(k,s){
 const {box,linen}=k;
 for(const x of [-1.68,1.68]){
  for(const z of [-1.26,1.26])box(linen,[x,1.22,z],[.21,2.44,.21]);
  box(s.deck,[x,2.53,0],[.19,.18,3.29]);
  planter(k,x*1.42,.33,s.accent);
 }
 for(let i=-4;i<=4;i++)box(s.deck,[0,2.7,i*.4],[4.14,.16,.13]);
 for(const z of [-.93,.93])bench(k,0,z,linen);
 box(k.clay,[0,.38,0],[.73,.76,.48]);
 box(linen,[0,.82,0],[2.25,.12,.87]);
}
function dacha(k,s){
 const {box,oval,glass,linen}=k;
 box(glass,[-1.28,1,0],[2.64,2,3.14]);
 for(const z of [-1.56,-.52,.52,1.56]){
  for(const x of [-2.6,.04])box(linen,[x,1,z],[.09,2,.09]);
  box(linen,[-1.28,2,z],[2.74,.09,.09]);
 }
 for(const x of [-2.6,-1.28,.04])box(linen,[x,2.01,0],[.09,.1,3.2]);
 for(const x of [.89,2.18]){
  box(s.deck,[x,.17,0],[1,.34,3.26]);
  box(k.soil,[x,.35,0],[.84,.04,3.08]);
  for(let i=-3;i<=3;i++)oval(x>1?k.foliage:s.accent,[x,.51,i*.43],[.65,.42,.41]);
 }
}
function woodland(k,s){
 const {box,oval,timber}=k;
 for(const x of [-2,2]){
  box(timber,[x,1.06,-.44],[.21,2.12,.21]);
  for(const z of [.85,1.36])oval(timber,[x,.29,z],[.61,.58,.58]);
 }
 for(let i=-9;i<=9;i++){
  const y=.58+i*i*.016;
  box(i%2?s.accent:k.linen,[i*.21,y,-.44],[.22,.32,1.28-.009*i*i]);
 }
 oval(timber,[0,.23,1.08],[1.04,.46,.99]);
 oval(s.deck,[0,.5,1.08],[1.3,.13,1.19]);
}
const retreats={nordic,modern,english,japanese,mediterranean,dacha,woodland};
export function renderRetreat(T,group,style){
 retreats[style.retreat](workshop(T,group),style);
}
export function renderCar(T,group){
 const {box,oval,paint,window,iron,linen,clay}=workshop(T,group);
 box(paint,[0,.64,0],[1.82,.65,4.27]);
 box(window,[0,1.14,-.27],[1.67,.53,2.66]);
 box(paint,[0,1.44,-.27],[1.65,.1,2.48]);
 for(const side of [-1,1]){
  box(paint,[side*.83,1.17,-.41],[.06,.5,.13]);
  box(linen,[side*.62,.78,2.14],[.46,.17,.06]);
  box(clay,[side*.62,.78,-2.14],[.46,.17,.06]);
  for(const z of [-1.4,1.4]){
   oval(iron,[side*.89,.36,z],[.32,.72,.72]);
   oval(paint,[side*1.03,.36,z],[.1,.39,.39]);
  }
 }
}
