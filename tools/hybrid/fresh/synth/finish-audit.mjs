// Feed a catalog assembled by synthetic.catalog. No images or trained models required.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {generate,sheet} from './core.mjs';
import {signedArea,wallBase} from './wings.mjs';
const lib=JSON.parse(readFileSync(process.argv[2]));
const row=(...values)=>console.log(values.join('\t'));
const ids=Object.keys(lib.materials);
row('plan','finish','themes','same_paint','swap_detected','checked_patterns','area','secondary','roof_range','trim_range','best','loss');
for(const plan of [...Object.keys(lib.plans),'extension']){
 const wing=plan==='extension';
 const input=wing?lib.wingExample:{plan};
 for(const finish of [...Object.keys(lib.finishes)].filter(k=>wing||k!=='wings')){
  const h=generate(lib,{...input,finish});
  const fixed=h.walls.map(w=>w.openings);
  const c={...h.c,fixed,roles:h.brief.roles};
  let same=0,detected=0;
  const roof=[],trim=[];
  for(const [theme,t] of lib.themes.entries()){
   const settings={...c,theme,material:ids[theme%ids.length],secondary:ids[(theme+1)%ids.length]};
   const a=generate(lib,settings),b=generate(lib,{...settings,texture:false});
   assert.deepEqual(h.walls,a.walls);
   assert.deepEqual(a.walls,b.walls);
   assert.deepEqual(a.metrics.finishes,b.metrics.finishes);
   const svg=sheet(a);
   assert.equal(svg.includes('<pattern'),!!(a.material.svg||Object.values(a.coatings).some(m=>m.svg)));
   assert.ok(!sheet(b).includes('<pattern'));
   const f=a.metrics.finishes;
   for(const w of f.walls){
    const face=a.walls[w.wall];
    const total=signedArea([...wallBase(face,false),...face.top.slice().reverse()]);
    const openings=face.openings.reduce((n,o)=>n+o.width*(o.t-o.b),0);
    assert.ok(Math.abs(total-openings-w.main-w.zones.reduce((n,z)=>n+z.area,0))<1e-6);
   }
   const v=f.palette.candidates[0];
   roof.push(v.roof);trim.push(v.trim);
   const swapped=generate(lib,{...settings,colors:{trim:t.colors.roof,roof:t.colors.trim}});
   assert.deepEqual(swapped.walls,h.walls);
   const alt=swapped.metrics.finishes.palette.candidates[0];
   if(t.colors.roof===t.colors.trim){
    assert.deepEqual(alt,v);same++;
   }else if(Math.abs(alt.roof-v.roof)+Math.abs(alt.trim-v.trim)>1e-8)detected++;
  }
  const f=generate(lib,{...c,paletteTarget:{roof:.35,trim:.15}}).metrics.finishes;
  const loss=roof.map((r,i)=>Math.abs(r-.35)+Math.abs(trim[i]-.15));
  const {selected}=f.palette;
  assert.ok(Math.abs(loss[selected]-Math.min(...loss))<1e-8);
  const range=a=>(Math.max(...a)-Math.min(...a)).toFixed(4);
  row(plan,finish,roof.length,same,detected,roof.length,f.area.toFixed(3),(f.area-f.main).toFixed(3),
   range(roof),range(trim),selected,loss[selected].toFixed(4));
 }
}
