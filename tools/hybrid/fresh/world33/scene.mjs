// Полный ввод остаётся отдельно от результата подбора и применения деталей.
import {isDeepStrictEqual as same} from 'node:util';
import {generate,sheet} from '../synth/core.mjs';
import {restore25,garden25} from '../synth/project25.mjs';
import {plots,validate} from '../synth/yard.mjs';
import {stairway,terrainProfile} from '../synth/yardTerrain.mjs';
import {catalog21} from '../synth/registry21.mjs';

const names=new Map(catalog21.map(([id,,,label])=>[id,label]));
const unique=values=>[...new Set(values)];

function details(h){
 const log=h.decor?.log??[];
 const applied=unique(log.filter(r=>r.status==='applied').map(r=>r.id));
 const requested=unique([...(h.c.decor?.items??[]),...(h.c.decor?.required??[])]);
 const skipped=unique([...requested,...log.map(r=>r.id)]).filter(id=>!applied.includes(id));
 return {requested,applied,skipped,labels:Object.fromEntries(unique([...applied,...skipped]).map(id=>[id,names.get(id)]))};
}

function context(h,project,cards){
 const state=project.yard;
 if(h.c.grade||h.c.site)return {mode:'site',garden:null,plan:null,
  reason:'Сад отключён. Использован уклон при доме или отдельная схема подхода.'};
 const card=cards.find(c=>c.id===state.house);
 const {style,rows,index}=garden25(h,state,card);
 const {plan,...measure}=rows[index];
 validate(plan);
 const alternatives=rows.map(({plan,...m},i)=>({row:i+1,retreat:plan.zones.retreat,...m}));
 const garden={plot:plots[state.plot].name,style:style.name,row:index+1,area:plan.area,
  items:plan.items.length,...measure};
 const terrain=state.grade?{...terrainProfile,stairs:stairway(plan.route,state.grade)}:null;
 return {mode:'garden',garden,plan,terrain,alternatives,style};
}

export function describe(lib,cards,kind,data,construct=generate){
 const full=kind==='G1';
 if(!full&&kind!=='I1')throw Error('Неизвестный вид проекта');
 if(full){
  const decoded=restore25(cards,JSON.stringify(data));
  if(!same(JSON.parse(JSON.stringify(decoded)),data))throw Error('Неполный проект или лишние поля');
 }
 const input=structuredClone(full?data.input:data);
 const h=construct(lib,input);
 const {volumes=[],windows=[]}=h.metrics.neighbours??{};
 const neighbours=volumes.map(v=>({...v,windows:windows.filter(w=>w.first?.id===v.id).length}));
 const house={floors:h.c.floors,openings:h.walls.reduce((n,w)=>n+w.openings.length,0),...details(h)};
 const land=full?context(h,data,cards):{mode:'input',garden:null,plan:null};
 const g=land.garden;
 const summary=[`Дом ${h.c.width} × ${h.c.depth} м, этажей — ${h.c.floors}, проёмов — ${house.openings}.`,
  g?`Участок «${g.plot}», ${g.area.toFixed(1)} м². Сад «${g.style}». Путь к площадке — ${g.path.toFixed(1)} м.`:
   land.reason??'Заданы только параметры генератора.',
  neighbours.length?`Соседних объёмов — ${neighbours.length}.`:''].join(' ').trim();
 return {summary,house,...land,neighbours,geometry:h,
  axes:{house:'XY, Y от улицы в глубину, м',garden:'XZ, Z = −Y, м',top:'От чистого пола первого этажа, м'}};
}

export function scene(lib,cards,kind,data){
 const observed=describe(lib,cards,kind,data);
 const svg=sheet(observed.geometry);
 if(/NaN|undefined|Infinity/.test(svg))throw Error('Повреждённый лист фасадов');
 return {svg,observed};
}
