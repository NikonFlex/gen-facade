import {COMPOSITIONS, PROFILES} from '../v2/dsl.mjs';

// Enumerate symbolic edit actions. This stage never queries the simulator.
export function addresses(graph) {
 const actions=[];
 for (const room of graph.rooms) {
  const count=room.walls.reduce((n,w)=>n+w.windows.length,0);
  for(const w of room.walls)for(const o of w.windows) {
   const address={room:room.id,floor:room.floor,wall:w.wall,ordinal:o.ordinal};
   if(count>1) actions.push({...address,op:'remove'});
   if(w.length>=2*o.width+.9)actions.push({...address,op:'split'});
   for(const dx of [-.4,.4])if(o.u+dx-o.width/2>=w.from+.15&&o.u+dx+o.width/2<=w.to-.15)
    actions.push({...address,op:'shift',dx});
  }
 }
 return actions;
}

export function edits(graph,p) {
 const raw=[
  ...COMPOSITIONS.flatMap(composition=>['regular','paired'].map(rhythm=>({composition,rhythm,ops:[]}))),
  ...PROFILES.map(profile=>({profile,ops:[]})),
  {order:p.order==='entry'?'observe':'entry',ops:[]},
  {order:'observe',rhythm:'regular',composition:'balanced',ops:[]},
  ...['flat','shed','hip','gable'].map(roof=>({roof,order:'observe'})),
  {style:13,material:'stone',decor:[5,11]}, {style:16,material:'plaster',decor:[5,109]},
  {style:1,material:'plaster',roof:'flat',order:'observe'},
  {style:3,material:'concrete',roof:'shed',order:'observe'},
  {decor:[]}, {decor:[5,11]}, {decor:[5,109]}, {decor:[98]},
  {ops:[]}, ...addresses(graph).map(op=>({ops:[op]})),
 ];
 const unique=new Map();
 for(const delta of raw){
  const change=Object.fromEntries(Object.entries(delta).filter(([k,v])=>JSON.stringify(p[k])!==JSON.stringify(v)));
  if(Object.keys(change).length)unique.set(JSON.stringify(change),change);
 }
 return [...unique.values()];
}
