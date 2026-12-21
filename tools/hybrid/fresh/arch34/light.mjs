// The solid under max(min(group)) is the union of solids under min(group).
// Only ray tests see this decomposition. Never add those volumes to the house.
export function lightGeometry(h){
 if(h.roofForm?.kind!=='compound')return h;
 const [planes,...more]=h.roofForm.groups;
 return {...h,planes,roofForm:null,blocks:[...h.blocks,...more.map(group=>({pts:h.pts,planes:group}))]};
}
