function replaceOnce(source, target, replacement, label) {
 const first = source.indexOf(target);
 if (first === -1) {
  throw new Error(`patchShutters: не найден фрагмент «${label}»`);
 }
 if (source.indexOf(target, first + target.length) !== -1) {
  throw new Error(`patchShutters: фрагмент «${label}» встречается более одного раза`);
 }
 return source.slice(0, first) + replacement + source.slice(first + target.length);
}

export function patchShutters(source) {
 if (typeof source !== 'string') {
  throw new TypeError('patchShutters: ожидается строка исходника trim21.mjs');
 }
 let out = source;

 // Pass wall index and keep opening index on kit context.
 out = replaceOnce(
  out,
  'function kit(h,o,opening,options){\n const {id,scale:s,color,d}=options;',
  'function kit(h,o,opening,options){\n const {id,scale:s,color,d,wall}=options;',
  'kit options',
 );
 out = replaceOnce(
  out,
  'return {h,o,d,id,s,l,r,b:o.b,t:o.t,parts,add,slab};',
  'return {h,o,d,id,s,l,r,b:o.b,t:o.t,parts,add,slab,wall,opening};',
  'kit return',
 );
 out = replaceOnce(
  out,
  'k=kit(h,o,opening,{id,scale,color,d});',
  'k=kit(h,o,opening,{id,scale,color,d,wall:w.index});',
  'kit call',
 );

 // Replace gf821 shutters sizing line without double-folding code 45.
 out = replaceOnce(
  out,
  'const fold=id===45&&id===k.h.c.gf821?2:1;\n const width=o.width/(2*fold),a=.058*s,z=.035*s*fold;',
  `const cfg=k.h.c.gf824;
 const onWall=Array.isArray(cfg?.walls)&&cfg.walls.includes(k.wall);
 const origEntry=Array.isArray(cfg?.original)?cfg.original.find(e=>e[0]===k.wall&&e[1]===k.opening):undefined;
 const origWidth=origEntry?origEntry[2]:o.width;
 const wantFold=cfg?.fold===true&&onWall&&[45,47,48].includes(id);
 const fold=(wantFold||(id===45&&id===k.h.c.gf821))?2:1;
 const keepBoards=Boolean(onWall&&(cfg?.fold===true||cfg?.boards===true));
 const boardWidth=keepBoards?origWidth/2:o.width/2;
 const width=o.width/(2*fold),a=.058*s,z=.035*s*fold;`,
  'gf821 shutters fold line',
 );

 // Pass fold and boardWidth into boarded() for codes 47 and 48.
 out = replaceOnce(
  out,
  'boarded(k,x,width,x<o.u);',
  'boarded(k,x,width,x<o.u,fold,boardWidth);',
  'boarded call',
 );
 out = replaceOnce(
  out,
  `function boarded({id,b,t,s,slab,add},x,width,left){
 const n=Math.max(3,Math.round(width/(.115*s))),pitch=width/n,z=.028*s;
 for(const i of range(n))slab(box(x+i*pitch,b,x+(i+1)*pitch-.004*s,t),z,'accent');
 if(id===47)return;
 const a=.065*s,lo=b+.18*(t-b),hi=t-.18*(t-b);
 for(const y of [lo-a,hi])add(box(x,y,x+width,y+a),z,.023*s,'accent');
 const p=left?x+width-a:x,q=left?x:x+width-a;
 add([[p,lo],[p+a,lo],[q+a,hi],[q,hi]],z,.023*s,'accent');
}`,
  `function boarded({id,b,t,s,slab,add},x,width,left,fold=1,boardWidth=width){
 const n=Math.max(3,Math.round(boardWidth/(.115*s)));
 if(n%fold)return;
 const count=n/fold,pitch=width/count,depth=.028*s,z=depth*fold;
 for(const layer of range(fold))for(const i of range(count)){
  const face=box(x+i*pitch,b,x+(i+1)*pitch-.004*s,t);
  add(face,layer*depth,depth,'accent');
 }
 if(id===47)return;
 const a=.065*s,lo=b+.18*(t-b),hi=t-.18*(t-b);
 for(const y of [lo-a,hi])add(box(x,y,x+width,y+a),z,.023*s,'accent');
 const p=left?x+width-a:x,q=left?x:x+width-a;
 add([[p,lo],[p+a,lo],[q+a,hi],[q,hi]],z,.023*s,'accent');
}`,
  'boarded definition',
 );

 return out;
}
