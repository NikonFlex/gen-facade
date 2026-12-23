import {catalog21} from '../fresh/synth/registry21.mjs';
import {effects21} from '../fresh/synth/appearance21.mjs';

const visibleCodes=new Set(catalog21.filter(([id,f])=>f!=='garden'&&!effects21.includes(id)).map(([id])=>id));
const model={living:150,other:100,rays:47,row:.75,errors:.1};
const rate=([hits,n])=>!n||hits/n>=model.row;
const useOf=(house,id)=>house.plan.zones.find(z=>z.id===id)?.use;
const fail={score:0,full:false,eligible:false,checks:{},light:null,other:null,privacy:null};
function requirements(house,brief,result,values){
 const {material,roof}=result.project.input;
 const has=id=>result.applied.includes(id);
 const wide=result.windows.some(o=>useOf(house,o.room)==='living'&&o.width>=1.8);
 const exposure=result.neighbourWindows.some(o=>o.use==='bedroom'&&o.first&&o.first.angle>=0&&!o.own);
 const checks={
  light:{livingLux:values.light>=250,wide},
  private:{privateStreet:values.privacy<=20,privateNeighbours:!exposure},
  modern:{simpleRoof:['flat','shed'].includes(roof),
   modernMaterial:['plaster','concrete','slats','metal','cassette','panel_grid'].includes(material),
   noColumns:![5,6,7,89].some(has)},
  classic:{pilasters:has(5),cornice:has(11)||has(109),
   classicMaterial:['plaster','stone','ashlar'].includes(material)},
 };
 if(!Object.hasOwn(checks,brief))throw Error('Неизвестный бриф');
 return checks[brief];
}
export function evaluate(house,brief,result){
 if(!result.ok)return {...fail};
 const q=result.quality;
 const minimum=uses=>Math.min(...Object.entries(result.lux)
  .filter(([id])=>uses.includes(useOf(house,id))).map(([,v])=>v));
 const light=minimum(['living']),other=minimum(['kitchen','bedroom']);
 const privacy=Math.max(...Object.values(result.rays201));
 if(![light,other,privacy,q.failRate].every(Number.isFinite))throw Error('Нет обмера');
 const gates={living:light>=model.living,other:other>=model.other,street:privacy<=model.rays,
  aligned:rate(q.aligned),rhythm:rate(q.rhythm),proportions:q.failRate<=model.errors};
 const eligible=Object.values(gates).every(Boolean);
 const checks=requirements(house,brief,result,{light,privacy});
 const flags=Object.values(checks),score=flags.filter(Boolean).length/flags.length;
 return {light,other,privacy,gates,eligible,checks,score,full:eligible&&score===1};
}

function groups(house,t){
 const relevant=t.result.windows.filter(o=>['living','kitchen','bedroom'].includes(useOf(house,o.room)));
 return Map.groupBy(relevant.sort((a,b)=>a.u-b.u),o=>JSON.stringify([o.room,o.floor,o.wall]));
}

export function windowChange(house,a,b){
 const left=groups(house,a),right=groups(house,b);
 if(left.size!==right.size)return true;
 return [...left].some(([key,x])=>{
  const y=right.get(key);
  return x.length!==y?.length||x.some((o,i)=>Math.abs(o.u-y[i].u)>=.3-1e-7);
 });
}
export function plasticChange(a,b){
 const x=a.result.project.input,y=b.result.project.input;
 const parts=t=>new Set(t.result.applied.filter(id=>visibleCodes.has(id)));
 return x.roof!==y.roof||(x.gableForm??null)!==(y.gableForm??null)||
  (x.material!==y.material&&x.finish!==y.finish)||parts(a).symmetricDifference(parts(b)).size>=3;
}
function dominates(a,b){
 const d=[a.score-b.score,a.light-b.light,a.other-b.other,b.privacy-a.privacy];
 return d.every(x=>x>=0)&&d.some(x=>x>0);
}
function pick(house,list){
 if(!list.length)return [];
 const distinct=(a,b)=>windowChange(house,a,b)&&plasticChange(a,b);
 const [first,...rest]=list;
 const pool=rest.filter(b=>distinct(first,b));
 for(const [i,b] of pool.entries()){
  const third=pool.slice(i+1).find(c=>distinct(b,c));
  if(third)return [first.slot,b.slot,third.slot];
 }
 return pool.length?[first.slot,pool[0].slot]:[first.slot];
}
export function select(house,brief,trials){
 const compare=(a,b)=>b.score-a.score||(brief==='private'?a.privacy-b.privacy:0)||
  b.light-a.light||a.privacy-b.privacy||b.other-a.other||a.slot-b.slot;
 const pool=trials.filter(t=>t.eligible).sort(compare);
 const front=pool.filter(t=>!pool.some(other=>dominates(other,t)));
 const rest=pool.filter(t=>!front.includes(t));
 return {front:front.map(t=>t.slot),portfolio:pick(house,[...front,...rest])};
}
