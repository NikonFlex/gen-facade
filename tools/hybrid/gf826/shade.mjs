function replaceOnce(source, target, replacement, label) {
 const first = source.indexOf(target);
 if (first === -1) {
  throw new Error(`patchShade: не найден фрагмент «${label}»`);
 }
 if (source.indexOf(target, first + target.length) !== -1) {
  throw new Error(`patchShade: фрагмент «${label}» встречается более одного раза`);
 }
 return source.slice(0, first) + replacement + source.slice(first + target.length);
}

export function patchShade(source) {
 if (typeof source !== 'string') {
  throw new TypeError('patchShade: ожидается строка исходника trim21.mjs');
 }
 let out = source;

 // Ensure GF8.24 patch was already applied.
 if (!out.includes('gf824') || !out.includes('wall:w.index')) {
  throw new Error('patchShade: ожидается trim21.mjs после патча GF8.24');
 }

 // Allow optional shade guide rail width override gFactor (in scale units).
 // When decor item 183 is present and link.shade is active on this wall, cap code 57 guide rail at 0.024*s.
 out = replaceOnce(
  out,
  'function shade({id,s,o,d,b,t,slab,add}){\n const a=d.outer.width/2,l=o.u-a,r=o.u+a,g=.042*s;',
  `function shade({h,wall,id,s,o,d,b,t,slab,add,gFactor}){
 const gf826Link=h.c.gf824?.link;
 const compact183=id===57&&gf826Link?.shade===true&&Array.isArray(gf826Link.walls)&&gf826Link.walls.includes(wall)&&Array.isArray(h.c.decor?.items)&&h.c.decor.items.includes(183);
 const a=d.outer.width/2,l=o.u-a,r=o.u+a,g=(compact183?Math.min(gFactor??.042,.024):(gFactor??.042))*s;`,
  'shade definition',
 );

 // In buildTrim, when h.c.gf824?.link?.shade === true on w.index for codes 57/58:
 // - restrict placement strictly to link.anchors [wall, opening, id]
 // - if standard g=0.042 fails fits/overlaps, try narrower rail widths without weakening checks
 out = replaceOnce(
  out,
  ` for(const [opening,o] of w.openings.entries()){
  if(o.kind!=='window'||o.shape&&o.shape!=='rect')continue;
  const d=supportDetail(items[opening],o,(opts.support??[]).filter(p=>p.opening===opening)),k=kit(h,o,opening,{id,scale,color,d,wall:w.index});
  if(draw(k)===false||!k.parts.length)continue;
  if(id===h.c.gf821&&[39,40,54].includes(id)){`,
  ` const gf826Link=h.c.gf824?.link;
 const gf826Shade=gf826Link?.shade===true&&(id===57||id===58)&&Array.isArray(gf826Link.walls)&&gf826Link.walls.includes(w.index)&&Array.isArray(gf826Link.anchors);
 for(const [opening,o] of w.openings.entries()){
  if(o.kind!=='window'||o.shape&&o.shape!=='rect')continue;
  if(gf826Shade&&!gf826Link.anchors.some(a=>a[0]===w.index&&a[1]===opening&&a[2]===id))continue;
  const d=supportDetail(items[opening],o,(opts.support??[]).filter(p=>p.opening===opening)),k=kit(h,o,opening,{id,scale,color,d,wall:w.index});
  if(gf826Shade){
   let chosen=null;
   for(const gFactor of [.042,.032,.024,.018,.012]){
    k.parts.length=0;k.gFactor=gFactor;
    if(draw(k)===false||!k.parts.length)continue;
    const candP=bounds(k.parts);
    if(fits(h,w,k,candP)&&!items.some((item,i)=>i!==opening&&overlaps(candP,item.outer))){chosen=candP;break;}
   }
   if(!chosen)continue;
   candidates.push({p:chosen,parts:k.parts});
   continue;
  }
  if(draw(k)===false||!k.parts.length)continue;
  if(id===h.c.gf821&&[39,40,54].includes(id)){`,
  'buildTrim shade loop',
 );

 return out;
}
