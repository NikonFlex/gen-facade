import * as T from './three.module.js';

// Y вверх, улица в +Z. У всех сторон X локально идёт слева направо.
const palettes=[
 ['#903b2e','#333d42','#fff1d2','#293738','#af6e40'],
 ['#a76246','#4e5353','#f5e1bb','#344c45','#4b5c48'],
 ['#d3b88a','#544537','#75452e','#372e28','#a86234'],
 ['#eee9df','#484c4a','#f7f4e8','#282f2f','#b47544']
];
export function build(h,plain=false){
 const model=new T.Group(),s=h.style, H=h.levels*h.pitch, W=h.w,D=h.d;
 const [wall,roof,trim,ink,wood]=palettes[s],stone='#aaa08d',glass='#476674';
 const batches=new Map();
 let ox=0,oz=0,cos=1,sin=0;
 function frame(i){
   cos=[1,0,-1,0,1][i];sin=[0,1,0,-1,0][i];
   ox=[-W/2,W/2,W/2,-W/2,0][i];oz=[D/2,D/2,-D/2,-D/2,0][i];
 }
 function pt(x,y,z){return [ox+cos*x+sin*z,y,oz-sin*x+cos*z]}
 function face(c,a,b,d,e){
   if(!batches.has(c))batches.set(c,[]);
   const v=batches.get(c);v.push(...a,...b,...d);if(e)v.push(...a,...d,...e);
 }
 function box(c,x,y,z,w,t,l){
   if(Math.min(w,t,l)<.00001)return;
   const p=(a,b,d)=>pt(x+a*w/2,y+b*t/2,z+d*l/2);
   const a=p(-1,-1,1),b=p(1,-1,1),d=p(1,1,1),e=p(-1,1,1),
         f=p(-1,-1,-1),g=p(1,-1,-1),k=p(1,1,-1),m=p(-1,1,-1);
   face(c,a,b,d,e);face(c,g,f,m,k);face(c,f,a,e,m);face(c,b,g,k,d);
   face(c,e,d,k,m);face(c,f,g,b,a);
 }
 function panel(a,b,y,u){
   if(b<=a||u<=y)return;
   box(wall,(a+b)/2,(y+u)/2,-.10,b-a,u-y,.20);
   if(plain)return;
   if(s===0){
     for(let x=Math.ceil((a+.018)/.205)*.205;x<b-.018;x+=.205)
       box('#a44835',x,(y+u)/2,.012,.036,u-y,.023);
   }
   if(s===1){
     for(let q=Math.ceil((y+.01)/.112);q*.112<u-.01;q++)
       face('#c99172',pt(a,q*.112,.002),pt(b,q*.112,.002),pt(b,q*.112+.008,.002),pt(a,q*.112+.008,.002));
   }
 }
 function opening(o,floor){
   const x=o.x,y=floor+o.low,t=floor+o.top,w=o.width,v=t-y,m=(t+y)/2;
   const entry=o.kind==='entry',glazed=o.kind==='patio',light=s<2?trim:ink;
   box(ink,x,m,-.109,w,v,.086);
   box(entry?wood:glass,x,m,-.052,w-.09,v-.09,.05);
   for(const a of [-1,1]){
     box(light,x+a*(w/2-.039),m,-.012,.078,v,.10);
     box(light,x,m+a*(v/2-.039),-.012,w-.156,.078,.10);
     if(!plain&&s<2)box(trim,x+a*(w/2+.043),m,.04,.088,v+.16,.088);
   }
   if(entry){
     if(!plain){
       for(let a=-4;a<=4;a++)box('#805035',x+a*.105,m,-.021,.009,v-.19,.015);
       box(glass,x,m+.37,.001,w*.55,v*.31,.06);
       box('#efbd66',x+.37,m-.09,.067,.038,.44,.05);
       for(const a of [-1,1]){
         box(ink,x+a*.81,m+.38,.083,.105,.32,.13);
         box('#ffe6a4',x+a*.81,m+.38,.162,.09,.19,.04);
       }
     }
   }else{
     const panes=glazed?2:s===2?3:w>1.5||s===1?2:1;
     for(let i=1;i<panes;i++)box(light,x+w*(i/panes-.5),m,-.004,.047,v-.11,.07);
     if(!plain&&(s===1||s===2||s===0)){
       const bars=s===1?2:1;
       for(let j=1;j<=bars;j++)box(light,x,y+v*(s===0?.71:s===2?.76:j/3),-.001,w-.14,.035,.065);
     }
     if(!plain&&!glazed)box(s<2?trim:ink,x,y-.038,.067,w+.23,.08,.19);
   }
   if(!plain&&s<2)box(trim,x,t+.068,.052,w+.24,.128,.115);
 }
 function porch(x,back){
   const width=back?W*.59:s===2?3.5:2.86,depth=back?2.45:s===2?2.12:1.55;
   box(back?wood:stone,x,-.105,depth/2,width,.21,depth);
   if(back){
     for(let i=1;i<16;i++)box('#70472e',x,.002,depth*i/16,width,.004,.009);
   }else{
     for(let i=0;i<2;i++)box(stone,x,-.22-i*.075,depth+.16+i*.32,2.1,.22-i*.09,.32);
   }
   if(plain)return;
   const y=h.pitch-.14;
   if(!back||s>1){
     const shade=back?depth:s===2?2:1.42;
     for(const a of [-1,1]){
       const px=x+a*(width/2-.18);
       box(s===1?trim:wood,px,y/2,shade-.18,.155,y,.155);
       if(s===1)for(const z of [.13,y-.14])box(trim,px,z,shade-.18,.265,.255,.265);
     }
     box(ink,x,y-.094,shade-.18,width,.19,.19);
     if(back||s===3){
       for(let i=0;i<=Math.ceil(width/.31);i++)
         box(wood,x-width/2+i*width/Math.ceil(width/.31),y+.025,shade/2,.095,.105,shade+.12);
     }else box(roof,x,y+.015,shade/2,width+.14,.12,shade+.09);
   }
 }
 frame(4);
 box(stone,0,-.183,0,W+.09,.36,D+.09);
 for(let i=0;i<h.levels;i++)box('#b38a62',0,i*h.pitch-.055,0,W-.39,.108,D-.39);
 for(let i=0;i<4;i++){
   frame(i); const side='SENW'[i],len=i%2?D:W;
   for(let f=0;f<h.levels;f++){
     const y=f*h.pitch;
     const row=h.openings.filter(o=>o.side===side&&o.level===f).sort((a,b)=>a.x-b.x);
     const corner=i%2?.20:0;
     let a=corner;
     for(const o of row){
       const left=o.x-o.width/2,right=o.x+o.width/2;
       panel(a,left,y,y+h.pitch);panel(left,right,y,y+o.low);panel(left,right,y+o.top,y+h.pitch);
       opening(o,y);a=right;
     }
     panel(a,len-corner,y,y+h.pitch);
     if(!plain&&s===2){
       for(const a of [0,.16])box(trim,len/2,y+h.pitch-.38+a,.054,len+.14,.079,.12);
     }
   }
   if(!plain){
     if(s<2)for(const x of [.071,len-.071])box(trim,x,H/2,.054,.143,H,.11);
     if(s===1&&h.levels===2)box(trim,len/2,h.pitch-.08,.055,len+.1,.108,.13);
     if(s===3&&i===0){
       for(const sign of [-1,1])for(let a=.77;a<h.hall/2-.035;a+=.083)
         box(wood,h.center+sign*a,H/2,.066,.059,H,.124);
     }
     box(s===0?trim:ink,len/2,H-.096,.07,len+.16,.14,.18);
   }
   if(i===0||i===2)porch(i===0?h.center:W-h.center,i===2);
 }
 frame(4);
 const e=h.overhang,X=W/2+e,Z=D/2+e,P=H+h.rise;
 if(s===0){
   const pitch=h.rise/(W/2),y=H-e*pitch;
   for(const sign of [-1,1]){
     const z=sign*D/2;
     face(wall,pt(-W/2,H,z),pt(W/2,H,z),pt(0,P,z));
     if(!plain){
       for(let x=-W/2+.1;x<W/2;x+=.205){
         const u=(W/2-Math.abs(x))*pitch;
         box('#a44835',x,H+u/2,z+sign*.012,.036,u,.023);
       }
       box(trim,0,H+h.rise*.41,z+sign*.055,.7,.74,.12);
       for(let j=-2;j<=2;j++)box(ink,0,H+h.rise*.41+j*.104,z+sign*.125,.54,.06,.035);
     }
     const x=sign*X;
     const a=pt(0,P,-Z),b=pt(x,y,-Z),c=pt(x,y,Z),d=pt(0,P,Z);
     const lift=v=>[v[0],v[1]+.145,v[2]];
     face(roof,lift(a),lift(b),lift(c),lift(d));face(roof,a,b,c,d);
     for(const [u,v] of [[a,b],[b,c],[c,d]])face(plain?roof:trim,u,v,lift(v),lift(u));
     if(!plain)for(let q=-Z+.16;q<Z;q+=.52)
       face('#56626a',pt(0,P+.15,q),pt(x,y+.15,q),pt(x,y+.15,q+.023),pt(0,P+.15,q+.023));
   }
   box(roof,0,P+.144,0,.15,.13,2*Z+.03);
 }else if(s<3){
   box(s===1?trim:wood,0,H+.019,0,2*X,.115,2*Z);
   box(roof,0,H+.118,0,2*X+.04,.105,2*Z+.04);
   const r=X-Z,y=H+.17;
   for(const q of [-1,1]){
     face(roof,pt(-X,y,q*Z),pt(X,y,q*Z),pt(r,P,0),pt(-r,P,0));
     face(roof,pt(q*X,y,-Z),pt(q*X,y,Z),pt(q*r,P,0));
   }
   box(roof,0,P,0,2*r+.06,.096,.14);
   if(!plain){
     const x=-W*.255;
     const bottom=H+.18,top=P+.66;
     box(s===1?wall:trim,x,(bottom+top)/2,-D*.12,.72,top-bottom,.76);
     box(ink,x,P+.72,-D*.12,.84,.12,.88);
   }
 }else{
   box(wall,0,H+.148,0,W+.09,.296,D+.09);
   box(ink,0,H+.312,0,W+.17,.058,D+.17);
   box('#777873',0,H+.345,0,W-.31,.03,D-.31);
 }
 for(const [color,vertices] of batches){
   const geo=new T.BufferGeometry();
   geo.setAttribute('position',new T.Float32BufferAttribute(vertices,3));
   geo.computeVertexNormals();
   const tint=plain?(color===glass?glass:color===ink||color===roof?'#696862':'#ede7d9'):color;
   const mesh=new T.Mesh(geo,new T.MeshStandardMaterial({color:tint,side:T.DoubleSide,roughness:.82}));
   mesh.name=color===wall?'Facade':'Part';mesh.castShadow=mesh.receiveShadow=true;model.add(mesh);
 }
 model.name=h.id;
 model.userData={plan:h.plan,style:h.style,north:'-Z',unit:'m',origin:'original synthetic study',construction:false};
 return model;
}
