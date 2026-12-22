import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {generate,elevation21} from '../fresh/synth/core.mjs';
import {lib,read} from '../gf88/scan.mjs';
import {otherRules,context,prepare} from './scope.mjs';
import {root,plan} from './render.mjs';
import {items} from './transfer.mjs';

export {otherRules};

export function guides(edges,top){
 return edges.map(([l,r])=>{
  const x=(l+r)/200;
  return '<line x1="'+x+'" x2="'+x+'" y1="0" y2="'+(-top)+'" stroke="#009eb7" stroke-width=".038" stroke-dasharray=".11 .08"/>';
 }).join('');
}

function svg(h,w,ids,before){
 const wall=h.walls[w];
 const marks=ids.map(i=>{
  const o=wall.openings[i];
  return '<path d="M'+(o.u-o.width/2)+' '+(-o.b+.06)+'h'+o.width+'" stroke="#fa4b21" stroke-width=".065"/>';
 });
 const text=elevation21(h,wall).replace(/<\/svg>$/,guides(before,h.eaves)+marks.join('')+'</svg>');
 return 'data:image/svg+xml;base64,'+Buffer.from(text).toString('base64');
}

function example(item,row){
 const {h,line,next,other,outside,cm}=context(prepare(item),row);
 const w=line.w,g=generate(lib,structuredClone(next));
 for(const [house,edges] of [[h,row.before],[g,row.after]]){
  line.ids.forEach((j,i)=>{
   const {u,width}=house.walls[w].openings[j];
   assert.ok(Math.abs((u-width/2)*100-edges[i][0])<1e-5&&Math.abs((u+width/2)*100-edges[i][1])<1e-5);
  });
 }
 return {...row,images:[h,g].map(x=>svg(x,w,line.ids,row.before)),other,outside,cm};
}

function select(rows,limits,shifted){
 const out=new Set();
 const pick=fn=>{const r=rows.find(fn);if(r)out.add(r)};
 const error=(r,k)=>r[k]&&r[k].some((x,i)=>(x>=limits[k][i])!==(r.truth[i]>=10));
 const hero=shifted.find(s=>s.other.includes('вертикаль')&&s.other.includes('симметрия'));
 pick(r=>r.name==='row10'&&r.id===hero.id&&r.wall===hero.wall&&r.floor===hero.floor);
 pick(r=>r.name==='move20'&&Math.min(...r.truth)>30&&r.before.length===3);
 pick(r=>r.name==='width20'&&r.truth[1]>=10);
 pick(r=>r.name==='wideAll');
 pick(r=>r.name==='move10'&&Math.max(...r.truth)<0);
 pick(r=>r.name==='decor'&&error(r,'template'));
 for(const prefix of ['511','461','481','491','501']){
  const where=r=>r.id.startsWith(prefix);
  pick(r=>where(r)&&!r.template);
  for(const k of Object.keys(limits))pick(r=>where(r)&&error(r,k));
  pick(r=>where(r)&&Math.max(...r.truth)>0&&Math.max(...r.truth)<10);
 }
 return [...out];
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const all=[...plan('hold'),...plan('menu'),...items()];
 const lookup=new Map(all.map(x=>[x.id,x]));
 const stats=read(root+'comparison.json');
 const rows=['hold','menu','transfer'].flatMap(s=>read(root+s+'-comparison.json'));
 const shifted=read(root+'scope.json').hold.filter(r=>r.name==='row10');
 stats.shift={n:shifted.length,other:shifted.filter(r=>r.other.length).length};
 const examples=select(rows,stats.thresholds,shifted).map(r=>example(lookup.get(r.id),r));
 for(const k of ['hold','menu','transfer'])delete stats[k].groups;
 const html=readFileSync(new URL('page.html',import.meta.url),'utf8');
 writeFileSync(root+'index.html',html.replace('/*DATA*/',()=>JSON.stringify({stats,examples}).replaceAll('<','\\u003c')));
 console.log(examples.length,'examples');
}
