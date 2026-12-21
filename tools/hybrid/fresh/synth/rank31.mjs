// SIGIR 1998, §2. The weights and descriptors are hypotheses, see gf31/protocol.md.
export const protocol31={count:5,lambda:.6,budget:100,seed:3100};
export const methods31=['random','rules','score','mmr'];

export function distance31(a,b){
 const union=new Set([...a.applied,...b.applied]);
 const both=a.applied.filter(id=>b.applied.includes(id)).length;
 const decor=union.size?1-both/union.size:0;
 const diff=a.features.filter((value,i)=>value!==b.features[i]).length;
 return (diff+decor)/(a.features.length+1);
}

function randomOrder(pool,seed){
 let state=seed;
 return new Map(pool.map(row=>{
  state=(Math.imul(state,1664525)+1013904223)>>>0;
  return [row,state/2**32];
 }));
}

function gain(row,chosen,method,options){
 if(method==='random')return options.order.get(row);
 if(method==='rules')return row.rules;
 if(method==='score'||!chosen.length)return row.score;
 const novelty=Math.min(...chosen.map(other=>distance31(row,other)));
 return options.lambda*row.score+(1-options.lambda)*novelty;
}

// A post-pilot exhibition rule. The four experimental methods never use this restriction.
function showcase(remaining,chosen){
 const roofs=new Set(chosen.map(r=>r.project.input.roof));
 const fresh=remaining.filter(r=>!roofs.has(r.project.input.roof));
 const eligible=fresh.length?fresh:remaining;
 const matched=eligible.filter(r=>r.hits.length);
 return matched.length?matched:eligible;
}

export function exhibit31(pool){
 return select(pool,'mmr',protocol31,showcase);
}

export function rank31(pool,method,options={}){
 return select(pool,method,options,rows=>rows);
}

function select(pool,method,{seed=protocol31.seed,lambda=protocol31.lambda},restrict){
 if(!methods31.includes(method)||!(lambda>=0&&lambda<=1))throw Error('Неизвестный метод или вес');
 const options={lambda,order:randomOrder(pool,seed)};
 const rows=[],used=new Set();
 while(rows.length<protocol31.count){
  const remaining=pool.filter(row=>!used.has(row.signature));
  if(!remaining.length)break;
  const ranked=restrict(remaining,rows).map(row=>({row,value:gain(row,rows,method,options)}));
  ranked.sort((a,b)=>b.value-a.value||a.row.id-b.row.id);
  const {row,value}=ranked[0];
  used.add(row.signature);
  rows.push({...row,value});
 }
 return {rows,missing:protocol31.count-rows.length};
}
