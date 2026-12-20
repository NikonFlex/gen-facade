// Inputs are the same unaltered settings as D66. Freeze the current free openings in each pair.
import {loadCases,sum,near} from './audit-cases.mjs';
const {sample,experiment,lib}=loadCases();
const row=(...values)=>console.log(values.join('\t'));
function measure(h){
 const m=h.metrics,items=m.details.flatMap(w=>w.items).filter(d=>d.kind==='window');
 const cells=items.flatMap(d=>d.cells);
 near(sum(cells,c=>c.width*c.height),m.glassArea);
 const f=m.finishes;
 near(f.area,f.exposed+sum(f.walls,w=>w.visible.trim));
 near(f.exposed,sum(f.palette.roles,r=>r.area));
 const widths=m.details.flatMap(w=>w.gaps.map(g=>g.after));
 for(const w of f.walls){
  const frames=m.details[w.wall].items;
  const length=sum(frames,d=>2*(d.outer.t-d.outer.b)+(d.kind==='window'?2:1)*d.outer.width);
  near(length,sum(w.visible.borders,b=>b.main+sum(b.parts,x=>x)));
 }
 return {cells:cells.length,glass:m.glassArea,ratio:m.glassRatio,trim:f.area-f.exposed,min:Math.min(...widths)};
}
function evaluate(set,grid,casing){
 const {values,reasons}=experiment(set,{grid,casing},(h,a)=>{
  near(h.metrics.windowArea,a.metrics.windowArea);
  return measure(h);
 });
 const avg=k=>values.length?(sum(values,x=>x[k])/values.length).toFixed(5):'-';
 const min=Math.min(...values.map(v=>v.min));
 return [set.length,values.length,avg('cells'),avg('glass'),avg('ratio'),avg('trim'),Number.isFinite(min)?min.toFixed(5):'-',reasons];
}
row('split','grid','casing','total','passed','mean_cells','mean_window_glass_m2','mean_glass_ratio','mean_trim_m2','min_pier_m','first_error');
for(const split of ['standard','court']){
 const set=sample(split);
 for(const grid of Object.keys(lib.grids))for(const casing of Object.keys(lib.casings))row(split,grid,casing,...evaluate(set,grid,casing));
}
