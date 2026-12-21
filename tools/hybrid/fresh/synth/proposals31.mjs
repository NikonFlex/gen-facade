import {proposals} from './looks31.mjs';
import {profiles21} from './styles21.mjs';
import {project24} from './project24.mjs';
import {snapshot25} from './project25.mjs';
import {plots,styles} from './yard.mjs';
import {ids as apertureIds} from './aperture21.mjs';

// Each attempt has its own stream so earlier refusals cannot shift later proposals.
function sampler(seed){
 let state=seed;
 return values=>{
  state=(Math.imul(state,1664525)+1013904223)>>>0;
  return values[Math.floor(state/4294967296*values.length)];
 };
}

function outline(lib,c,pick){
 if(c.plan==='bar')return;
 // Preserve aligned edges by mapping each distinct coordinate just once.
 const warp=v=>[0,1].includes(v)?v:+(v+pick([-.04,-.02,0,.02,.04])).toFixed(2);
 const coords=[new Map(),new Map()];
 c.points=lib.plans[c.plan].points.map(pair=>pair.map((v,i)=>{
  if(!coords[i].has(v))coords[i].set(v,warp(v));
  return coords[i].get(v);
 }));
}

function extension(lib,c,pick){
 if(c.plan!=='bar')return;
 if(c.floors===2&&pick([true,true,false])){
  const roof=pick(['shed','flat','gable']),side=pick([1,3]);
  const rise=roof==='flat'?0:pick(lib.wingSampling.rise);
  c.wings=[{wall:side,from:pick([.6,1.2,1.8]),to:c.depth-pick([.6,1.2]),
   depth:pick(lib.wingSampling.depth),floors:1,roof,rise}];
 }
 if(pick([true,false])){
  const outdoor=lib.deckSampling;
  c.decks=[{wall:2,floor:1,u:c.width/2,span:pick(outdoor.span),
   projection:pick(outdoor.projection),cover:pick([true,false])}];
 }
}

function volume(lib,card,look,pick){
 const {plan,floors}=card.input;
 const width=pick(lib.sampling.width),depth=pick(lib.sampling.depth);
 const entryAt=look.entryAt,span=Math.min(look.span,2*width*Math.min(entryAt,1-entryAt)-1);
 const deck=floors===1&&['both','balcony'].includes(look.deck)?'terrace':look.deck;
 const c={plan,floors,width,depth,deck,entryAt,span,grade:0,projection:look.projection,
  canopy:deck==='terrace'&&pick([true,false]),level:pick([3,3.15,3.3]),
  profile:look.profile,composition:look.composition,pitch:pick(lib.sampling.pitch),
  rhythm:pick(['regular','auto']),seed:pickSeed(pick)};
 outline(lib,c,pick);
 extension(lib,c,pick);
 return c;
}

function pickSeed(pick){
 const digits=[0,1,2,3,4,5,6,7,8,9];
 return Number(Array.from({length:6},()=>pick(digits)).join(''));
}

function roofing(c,source,look,pick){
 const bar=c.plan==='bar'&&!c.points&&!c.recess&&!c.bay&&!c.upper;
 delete c.gableForm;
 c.fold=0;
 c.roof=pick([source.roof??look.roof,look.roof,look.roof]);
 if(c.roof==='hip'&&!bar&&c.plan!=='cut')c.roof='gable';
 if(c.roof==='flat'&&pick([true,false,false]))c.roof='shed';
 if(bar&&c.roof==='gable'){
  const form=pick([source.gableForm,'half','cross',null,null]);
  if(form)c.gableForm=form;
 }
 const rise=look.roof==='flat'?1.5:look.rise;
 c.rise=c.roof==='flat'?.4:Math.min(4,Math.max(.4,+(rise*pick([.65,.8,.9,1,1.1,1.2])).toFixed(2)));
}

// Alternative treatments compete within a family. These are experimental combinations.
function accents(c,pick){
 const groups={
  modern:[[13,33,34],[43,44,57,58],[74,77],[142,143]],
  timber:[[9,12,17],[43,47,48,54],[75,78,79],[121,129]],
  brick:[[8,18,19],[38,41,42,45],[75,77,80],[69,70]],
  masonry:[[10,11,12,14],[38,40,42,46,55],[75,76,80],[53,69]]
 };
 const family=['slats','concrete','metal','cassette','panel_grid','profiled_sheet'].includes(c.material)?'modern':
  ['brick','brick_long','clinker'].includes(c.material)?'brick':
  ['ashlar','plaster','stone'].includes(c.material)?'masonry':'timber';
 const [wall,trim,porch,detail]=groups[family];
 const extra=[pick(wall),pick(trim),pick(detail),pick([71,72,73]),pick([179,180,182,183])];
 if(!c.canopy&&c.deck!=='both')extra.push(pick(porch));
 if(c.deck!=='none')extra.push(pick([85,87,103,104]));
 if(!c.fixed&&c.roof==='gable'&&!c.gableForm)extra.push(pick([26,27,28,29,36,124,125,126]));
 return extra;
}

function decor(c,source,pick){
 const items=c.roof==='flat'?[127,128]:[109,111,116,117,118,119,120];
 if(c.roof==='gable')items.push(110,112,113);
 if(c.roof==='gable'&&pick([true,false]))items.push(114,115);
 items.push(...source.decor.items,pick([133,134,135,136]),pick([137,138,139,140]),68);
 if(c.deck!=='none')items.push(pick([90,91,93]),pick([98,99,100]));
 if(c.floors===2&&c.deck==='both')items.push(pick([94,95,96,97]));
 if(pick([true,false]))items.push(37);
 const roofPattern=pick(['tile_roof','metal_roof','shingle_roof']);
 items.push(...accents(c,pick));
 const usable=id=>(!c.gableForm||![124,125,126,131,132].includes(id))&&(!c.fixed||!apertureIds.includes(id));
 const selected=items.filter(usable);
 if(c.fixed)selected.push(...(c.decor?.items??[]).filter(id=>apertureIds.includes(id)));
 const result={...structuredClone(source.decor),items:[...new Set(selected)],roofPattern};
 if(c.fixed&&c.decor){
  for(const key of ['forbid','required','locks','hearth','families','density'])
   if(Object.hasOwn(c.decor,key))result[key]=c.decor[key];
  if(c.decor.overrides)result.overrides={...result.overrides,...c.decor.overrides};
 }
 return result;
}

function dress(lib,c,{source,look},pick){
 roofing(c,source,look,pick);
 c.theme=look.theme;
 c.material=look.material;
 c.casing=look.casing;
 c.grid=pick([source.grid,...lib.detailSampling.grid]);
 c.secondary=source.secondary;
 if(c.upper)return;
 c.finish=c.wings?.length?'wings':pick(lib.finishSampling);
 c.decor=decor(c,source,pick);
}

function site(cards,card,pick){
 const plot=pick([...plots.keys()]),garden=pick([...styles.keys()]);
 const priority=pick(['sun','street','path','view']);
 return project24(cards,new URLSearchParams({house:card.id,plot,garden,grade:pick([0,1,-1]),priority}));
}

export function proposals31(lib,base,{style,mode,seed,budget}){
 const profile=profiles21.find(p=>p.id===style);
 if(!profile||!['fixed','free'].includes(mode))throw Error('Неизвестный профиль или режим');
 if(!Number.isSafeInteger(seed)||!Number.isSafeInteger(budget)||budget<0)throw Error('Проверьте зерно и бюджет');
 const fixed=mode==='fixed';
 if(fixed&&!Array.isArray(base?.input?.fixed))throw Error('Нужен план с заданными проёмами');
 const sources=lib.houses.filter(h=>h.style===style);
 const locked=sources.filter(h=>h.locked);
 const cards=fixed&&locked.length?locked:sources.filter(h=>!h.locked);
 if(!cards.length)throw Error('Нет исходных проектов профиля '+style);
 const looks=proposals(profile);
 return Array.from({length:budget},(_,i)=>{
  const pick=sampler(Math.imul(seed+i,0x9e3779b1)^style);
  const card=cards[((seed%cards.length)+cards.length+i)%cards.length],look=pick(looks);
  const c=fixed?structuredClone(base.input):volume(lib,card,look,pick);
  dress(lib,c,{source:card.input,look},pick);
  if(fixed)return snapshot25(c,structuredClone(base.yard),[...base.camera],base.focus);
  return snapshot25(c,site(lib.houses,card,pick),[pick([-.75,-.53,.61,.8]),.3,.88],true);
 });
}
