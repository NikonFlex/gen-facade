import '../gf827/install.mjs';
import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';

// Constrain proposals before checking collisions. No change to fits or record's bounds checks.
const filters = new Map([
 ['trim21', ['  if(gf826Shade&&!gf826Link.anchors.some', `  const sites=h.c.gf824?.sites;
  if(sites&&[45,47,48].includes(id)&&!sites.some(([code,wall,i])=>code===id&&wall===w.index&&i===opening))continue;`]],
 ['decor21', [' const candidates=reason?[]:generateParts(ctx,w,id,opts);', ` const sites=h.c.gf824?.sites;
 if(sites&&[13,17].includes(id)&&!sites.some(([code,wall])=>code===id&&wall===w.index))
  reason||='На исходной стене нет такой детали';`]],
].map(([file,pair])=>[new URL('../fresh/synth/'+file+'.mjs',import.meta.url).href,pair]));

registerHooks({load(url,ctx,next){
 const module=next(url,ctx);
 if(!filters.has(url))return module;
 const [anchor,code]=filters.get(url);
 const source=Buffer.from(module.source).toString();
 assert.equal(source.split(anchor).length,2,url);
 return {...module,source:source.replace(anchor,code+'\n'+anchor)};
}});
