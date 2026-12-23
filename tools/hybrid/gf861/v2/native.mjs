// Verbatim control from frozen v0.1. The source equivalence test guards against drift.
import {rankFacades} from '../../fresh/arch35/facade.mjs';
import {variants} from '../../fresh/arch35/refine.mjs';
import {refineGrid} from '../../fresh/arch37/catalogue.mjs';
import {lib} from '../../gf88/scan.mjs';
import {compile,refine} from '../engine/index.mjs';
import {budget,K} from '../search.mjs';

function nativeInputs(house){
 const {roof,gableForm,decor,finish}=house.project.input;
 const base={style:null,native:true,decor,finish,roof:{type:roof,form:gableForm??null},ops:[]};
 const order=roof==='gable'?'gable':'entry';
 return [{...base,composition:'balanced',rhythm:'regular',order:'observe'},
  ...['balanced','quiet','open'].flatMap(composition=>['regular','paired']
   .map(rhythm=>({...base,composition,rhythm,order})))];
}

function refineTrial(house,program,fixed){
 let snapped;
 try{snapped=refineGrid(fixed)}
 catch(e){
  if(e.constructor!==Error)throw e;
  return {ok:false,reason:e.message,calls:0,diagnostics:[{code:'GRID_CHECK',direction:'Согласовать размеры'}]};
 }
 return refine(lib,house,program,snapped);
}
export function native(house,brief){
 const bank=budget(house,brief),scenes=[],rows=[];
 for(const program of nativeInputs(house)){
  let scene,study;
  const hooks={onHouse:h=>{scene=h},onStudy:s=>{study=s}};
  const {result}=bank.attempt(program,()=>compile(lib,house,program,hooks));
  scenes.push(scene);
  rows.push(result.ok&&study.light>0?{...study,composition35:result.quality}:{reason:result.reason||'Нет света'});
 }
 if(rows.some(r=>!r.reason)){
  const {previous}=rankFacades(rows),i=rows.indexOf(previous);
  const options=variants(scenes[i],house.plan).slice(0,K-rows.length);
  for(const {name,fixed} of options){
   const p=bank.trials[i].program;
   const trial=bank.attempt(p,()=>refineTrial(house,p,fixed));
   trial.refinement={name,from:i+1,fixed};
  }
 }
 return bank.finish('b0');
}

export function reuse(house,baseline,brief){
 const bank=budget(house,brief);
 for(const t of baseline.trials){
  const copy=bank.attempt(t.program,()=>t.result);
  if(t.refinement)copy.refinement=t.refinement;
  copy.replay=true;
 }
 return bank.finish('b0');
}
