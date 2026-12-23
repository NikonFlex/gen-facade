import {read} from '../gf88/scan.mjs';
import {pathToFileURL} from 'node:url';
import {grammar,promptFor} from './grammar.mjs';
import {play} from './search.mjs';
import {briefs} from './panel.mjs';

export function sample(){
 const dir='outputs/series441/source/houses/h01/';
 const project=read(dir+'project.json'),plan=read(dir+'plan.json');
 const doors=project.input.fixed.map(row=>row.filter(o=>o.kind!=='window'));
 project.input.fixed=null;
 return {id:'calibration',project,plan,doors,outline:'t'};
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const house=sample();
 if(process.argv[2]==='prompt'){
  console.log(JSON.stringify({prompt:promptFor(house,briefs[2].text,grammar(house),[])}));
 }else{
  const logitTest=async()=>({logits:[0,1,2,3,4,5,6,7,8,9]});
  const result=await play(house,briefs.slice(0,1),logitTest);
  for(const t of result.tasks){
   console.log(t.method,t.portfolio,t.trials.map(s=>s.result.ok?[s.eligible,s.light,s.privacy]:s.result.reason));
  }
 }
}
