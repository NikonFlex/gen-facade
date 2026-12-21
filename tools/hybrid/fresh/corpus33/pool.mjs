import {readFileSync,writeFileSync} from 'node:fs';
import {load} from '../world33/cases.mjs';
import {proposals31} from '../synth/proposals31.mjs';
import {Constraint} from '../synth/core.mjs';
import {configCheck,decorate,inspect} from './candidate.mjs';
import {hash} from '../pool32.mjs';

const [site,settings,out,shard='0/1']=process.argv.slice(2);
const config=JSON.parse(readFileSync(settings));
configCheck(config);
const {lib}=load(site);
const [part,total]=shard.split('/').map(Number);
function evaluate(p,i,style){
 const n=config.seed+i,id='p'+String(style).padStart(2,'0')+'-'+n;
 const project=decorate(p,parseInt(hash([style,n]).slice(0,8),16)%3,p.input.seed);
 try{
  return inspect(lib,project,style,id).row;
 }catch(e){
  if(e.constructor!==Error&&!(e instanceof Constraint))throw e;
  return {id,style,project,reason:e.message};
 }
}
for(const [index,style] of config.styles.entries()){
 if(index%total!==part)continue;
 const proposals=proposals31(lib,null,{...config,mode:'free',style});
 const rows=proposals.map((p,i)=>evaluate(p,i,style));
 const pool=rows.filter(r=>!r.reason);
 const counts=[1,2].map(n=>pool.filter(r=>r.floors===n).length);
 console.log('profile',style,counts,rows.find(r=>r.reason)?.reason??'');
 writeFileSync(out+'/'+style+'.json',JSON.stringify({config,rows}),{flag:'wx'});
}
