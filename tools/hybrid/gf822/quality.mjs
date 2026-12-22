import {isDeepStrictEqual} from 'node:util';
import {measureFacade} from '../fresh/arch35/facade.mjs';
import {roofAt} from '../fresh/synth/core.mjs';
import {outlets} from '../fresh/synth/outlets31.mjs';
import {findRoom} from '../gf5/geometry.mjs';
import {inspectDrain} from '../gf8/linked/drain.mjs';
import {diagnostics} from '../gf85/quality.mjs';
import {screen} from '../gf810/menu.mjs';
import {grade} from '../gf819/scan.mjs';

const eps=1e-6;
const equal=(x,y)=>Math.abs(x-y)<=eps;
const matchingBelt=(z,b)=>z.wall===b.wall&&z.material===b.material&&z.role===b.role&&
 ['from','to','bottom','top'].every(k=>equal(z[k],b[k]));

function firstSix(before,h,checks){
 const {zones}=h.metrics.finishes;
 const belt=before.c.finish!=='base'||before.metrics.finishes.zones.every(b=>
  zones.some(z=>matchingBelt(z,b)));
 const accent=h.c.finish==='entry'&&zones.find(z=>z.role==='accent'&&
  h.walls[z.wall].openings.some(o=>o.kind==='entry'&&o.u>=z.from&&o.u<=z.to));
 const contrast=!accent||accent.main.delta>=.10-eps;
 const {covered}=inspectDrain(h,{outletsFn:outlets,roofAtFn:roofAt});
 return [...checks.map(n=>n===0),covered,belt,contrast].map(pass=>({pass}));
}

function validWidths(before,fixed){
 const {rooms,level}=before.c;
 const windows=before.walls.flatMap(({index,openings})=>openings.flatMap((o,i)=>{
  if(o.kind!=='window')return [];
  const living=findRoom(rooms,level,index,o).use==='living';
  return [{wall:index,living,delta:fixed[index][i].width-o.width}];
 }));
 const walls=new Set(windows.filter(w=>w.living).map(w=>w.wall));
 // One coherent edit for the whole house. A wall with no living room is protected.
 return [0,.05,.10].some(step=>[false,true].some(group=>
  windows.every(w=>equal(w.delta,(group?walls.has(w.wall):w.living)?step:0))));
}

function placement(before,h,project){
 const {fixed}=project.input;
 const built=h.walls.map(w=>w.openings);
 if(!isDeepStrictEqual(built,fixed)||!isDeepStrictEqual(h.c.fixed,fixed))
  return 'Расположение проёмов в доме расходится с проектом';
 if(before.walls.length!==built.length)return 'Изменилось число стен';
 for(const [i,w] of before.walls.entries()){
  if(built[i].length!==w.openings.length)return 'Изменилось число проёмов на стене '+(i+1);
  for(const [j,o] of w.openings.entries()){
   const next=built[i][j];
   const restored=o.kind==='window'?{...next,width:o.width}:next;
   if(!isDeepStrictEqual(restored,o))return 'Изменены защищённые поля проёма '+(j+1)+' на стене '+(i+1);
  }
 }
 if(!validWidths(before,fixed))return 'Недопустимая комбинация ширин окон';
 // screen checks the catalogue grid and the row, vertical, mirror and whole-wall constraints.
 const issues=screen(before,project);
 return [...new Set(issues.map(x=>x.wall?'Стена '+x.wall+' — '+x.rule:x.rule))].join('. ');
}

export function quality(state,h,signals,project={input:h.c}){
 const {before,base}=state;
 const m=measureFacade(h);
 const checks=[m.corner,m.pier,m.aspect].map(([ok,count])=>count-ok);
 const q=diagnostics(firstSix(before,h,checks),h);
 const flags=q.rules.map(r=>r.pass);
 const mismatch=isDeepStrictEqual(checks,signals.checks)?'':'Расхождение проверок проёмов с движком';
 const reason=[placement(before,h,project),grade(base.flags,flags),mismatch].filter(Boolean).join('. ');
 return {ok:!reason,reason,a:q.a,flags};
}
