function details(h){
 const map=new Map();
 for(const part of h.decor.parts){
  const {wall,id,opening}=part;
  const key=JSON.stringify([wall,id,opening??null]);
  if(!map.has(key))map.set(key,{wall:wall+1,id,opening:opening==null?null:opening+1});
  if(id===47){
   const lengths=part.points.map(([u])=>Math.min(u,h.walls[wall].length-u));
   const item=map.get(key);
   item.gap=Math.min(item.gap??Infinity,...lengths);
  }
 }
 return map;
}

export function decorFlags(before,after){
 const old=details(before),now=details(after),issues=[];
 for(const [key,item] of old){
  const next=now.get(key);
  if(!next)issues.push({...item,kind:'lost'});
  else if(item.id===47&&next.gap<.15-1e-7&&next.gap<item.gap-1e-7)
   issues.push({...item,kind:'shutter',after:next.gap});
 }
 for(const [key,item] of now)if(!old.has(key))issues.push({...item,kind:'added'});
 return issues;
}
