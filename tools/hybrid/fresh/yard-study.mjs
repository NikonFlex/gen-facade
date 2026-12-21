// gf#841. Paired geometric screening of the flat research gallery, no scene edits.
import assert from 'node:assert/strict';
import {geometryOnly} from './synth/core.mjs';
import {houseInput,layout,plots,styles} from './synth/yard.mjs';
import {solar} from './synth/shade.mjs';
import {yardRays} from './synth/yardRays.mjs';
import lib from './synth/library.json' with {type:'json'};

const h=geometryOnly(lib,houseInput);
assert.equal(h.metrics.rooms.length,0);
assert.equal(h.c.sightlines,null);
const density=process.argv.includes('--fine')?2:1;
const {panes,diff,sum,samples,gardenBoxes,screens,body,structure,patio,perimeter,exposure,windowLinks}=yardRays(h,density);
assert.equal(panes.length,7);
const solarCases=[];
for(const day of [80,172,355])for(const front of [0,90,180,270]){
 const cfg={latitude:60,longitude:30,utc:3,day,front};
 const dirs=samples(48*density,t=>solar(cfg,24*t)).filter(p=>p.altitude>0).map(p=>p.dir);
 const glass=[];
 for(const {normal:[a,b],glazing} of panes)for(const p of glazing)for(const d of dirs){
  if(d[0]*a-d[2]*b>0&&!body(p,d)&&!structure(p,d))glass.push([p,d]);
 }
 solarCases.push({day,front,dirs,glass});
}
const modes=['before','after','adaptive'];
if(process.argv.includes('--plans')){
 const scenes=plots.flatMap(plot=>styles.map(style=>({
  name:plot.name+' · '+style.name,ring:plot.ring,house:h.pts.map(([x,z])=>[x,-z]),
  eyes:panes.map(({w,u})=>{const [x,z]=basis(w).point(u,-1);return [x,-z]}),
  plans:modes.map(mode=>{
   const {zones,items,route}=layout(plot,style,{mode});
   return {zones,route,items:items.map(t=>[+t.x.toFixed(2),+t.z.toFixed(2),t.id<=155])};
  })
 })));
 console.log(JSON.stringify(scenes));
 process.exit(0);
}
// Stress-test the two empty sight sets independently of the solar time grid.
if(process.argv.includes('--eyes')){
 console.log('scene\tmode\tshiftM\tn\tbare\tgarden\teyes');
 for(const scene of [45,48])for(const mode of ['after','adaptive']){
  const style=styles[(scene-1)%7],plan=layout(plots[Math.floor((scene-1)/7)],style,{mode});
  const [x,z,u,v]=plan.zones.retreat;
  const blocked=screens(gardenBoxes(style,plan),1-1e-8);
  const targets=samples(16,t=>samples(12,q=>[x+t*(u-x),1.32-h.c.base,z+q*(v-z)])).flat();
  for(const shift of [-.35,0,.35])console.log([scene,mode,shift,...windowLinks(targets,blocked,shift)].join('\t'));
 }
 process.exit(0);
}
const emit=row=>console.log(row.join('\t'));
const fields=['street','edge','upper','view','inward'].flatMap(id=>[id+'N',id+'Bare',id,...(['view','inward'].includes(id)?[id+'Eyes']:[])]);
emit(['scene','mode','day','front','daySamples','deckN','deckBare','deck','glassN','glassBare','glass','routeM',...fields]);
for(const [i,plot] of plots.entries())for(const [j,style] of styles.entries()){
 if(density===2&&j!==i%styles.length)continue;
 for(const mode of modes){
  const plan=layout(plot,style,{mode}),{zones,ring}=plan;
  const boxes=gardenBoxes(style,plan),blocked=screens(boxes,1-1e-8),shade=screens(boxes);
  const street=samples(21*density,t=>[ring[0][0]+t*(ring[1][0]-ring[0][0]),1.6-h.c.base,10]);
  const seats=patio(zones.retreat,1.2),floor=patio(zones.retreat,.001);
  const links=[...exposure(street,seats,blocked),...exposure(perimeter(ring,1.6),seats,blocked),
   ...exposure(perimeter(ring,4.6),seats,blocked),...windowLinks(seats,blocked),...windowLinks(street,blocked)];
  const length=plan.route?sum(plan.route.slice(1).map((p,k)=>Math.hypot(...diff(p,plan.route[k])))):
   zones.walk[0]+.5-zones.entry[2]+3.025+12+zones.walk[0]+.5-zones.retreat[2];
  for(const {day,front,dirs,glass} of solarCases){
   let bare=0,sun=0;
   for(const p of floor)for(const d of dirs){
    if(body(p,d)||structure(p,d))continue;
    bare++;
    if(!shade(p,d))sun++;
   }
   const lit=glass.filter(([p,d])=>!shade(p,d)).length;
   emit([1+i*styles.length+j,mode,day,front,dirs.length,dirs.length*floor.length,bare,sun,
    dirs.length*sum(panes.map(p=>p.glazing.length)),glass.length,lit,length.toFixed(3),...links]);
  }
 }
}
