import {profiles21} from '../../fresh/synth/styles21.mjs';
import {catalog21} from '../../fresh/synth/registry21.mjs';
import {describe} from './dsl.mjs';

const styles=profiles21.map(s=>s.id+'='+s.label+'['+s.items+']').join(';');
const details=catalog21.filter(([id])=>![21,30,35,175].includes(id)).map(([id,,,label])=>id+'='+label).join(';');
const objectives={
 light:'livingLux: all living rooms >=250 lux. wide: at least one living window >=1.80m wide. Maximize minimum living lux.',
 private:'privateStreet: every bedroom <=20 visible points of 201. privateNeighbours: no bedroom window facing a neighbour (non-own, angle >=0). Minimize worst bedroom rays.',
 modern:'simpleRoof flat/shed, modernMaterial plaster/concrete/slats/metal/cassette/panel_grid, noColumns avoid applied 5,6,7,89.',
 classic:'pilasters applied 5, cornice applied 11 or 109, classicMaterial plaster/stone/ashlar.',
};
function instructions({house,brief,graph}){
 return [
  'Act solely as a facade designer. No tools, no files. Output compact JSON only, no markdown. Fixed plan and doors. Russian client request:',
  brief.text,objectives[brief.id],
  'Only eligible designs count. Hard gates: living >=150 lux, each kitchen and bedroom >=100 lux, each bedroom <=47 visible street samples of 201, aligned and rhythm >=75%, failed proportions <=10%. Maximize brief satisfaction first.',
  'Produce a portfolio of 2-3 eligible concepts. Each pair must differ BOTH in habitable windows (living, kitchen or bedroom count/location by room+wall, or centre move >=0.3m) AND architecture (roof type, or material AND finish, or >=3 changed applied house details excluding landscape/effects).',
  'Schema of EACH full program (not of patches):',describe(house),
  'Style supplies default details, decor adds codes. Unsupported details may be skipped. Cut codes 21,30,35,175 are disabled. All arrays including bands, decor and ops may be empty.',
  'Catalogue uses common widths per room type and aligns floors before ops. If ANY window has to shrink or grow by over 0.50 m the WHOLE design fails before ops. Nominal widths tall 1.36, narrow 0.78, wide 2.35, band 3.35. Composition open increases glazing/count, quiet reduces, balanced is intermediate. Hedge over these settings including moderate sizes and regular rhythm; never repeat a rejected window strategy hoping a change of finish alone will fix it.',
  'Every program builds windows from scratch. Graph windows refer to the baseline only. Composition, profile, order and rhythm may change them. Tops level automatically. Ops run sequentially. Room id string, floor from 1, wall from 0, ordinal from 0 ordered by u in room/floor/wall. Never remove last room window. Split creates TWO equally wide windows with 0.6m gap centred in room interval. Keep 0.15m to room edges and 0.45m between openings, retain vertical axes across floors. Use ops selectively.',
  'Styles and defaults: '+styles,'Extra codes: '+details,'Plan graph: '+JSON.stringify(graph),
 ].join('\n');
}
function feedback(t){
 const {rooms,...summary}=t.passport;
 const windows=rooms.map(r=>[r.id,r.lux,r.rays201,r.failed,r.windows.map(w=>[w.wall,w.ordinal,w.u,w.width,w.neighbour])]);
 return {...summary,dsl:t.dsl,applied:t.result.applied,rooms:windows};
}
export function promptFor(context,trials,parents){
 const task=trials.length?[
  'Previous attempts. Room rows=[id,lux,rays201,failures,windows], window=[wall,ordinal,u,width,neighbour]. Null means unmeasured.',
  JSON.stringify(trials.map(feedback)),
  'Choose base slots ONLY from this ranked list: '+JSON.stringify(parents)+'. Fix specific failures while preserving good features. Also diversify the portfolio. No duplicate attempts.',
  'Return exactly {"patches":[{"base":integer,"changes":object},...]} with THREE independent patches. Each replaces 1 to 4 full program keys, all omitted keys preserved. Arrays replace whole arrays. No new keys. Never patch another patch from this batch.',
 ]:[
  'Return exactly {"programs":[...]} containing NINE complete independent program objects. First THREE must already form three deliberately different strong concepts for this client. Then six further alternatives. Hedge against geometry failures, include simple and ambitious options.',
 ];
 return [instructions(context),...task].join('\n');
}
