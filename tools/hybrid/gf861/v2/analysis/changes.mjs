import {readFileSync} from 'node:fs';
import {windowChange,plasticChange} from '../../judge.mjs';

const root=process.argv[2]??'outputs/gf861-v2',read=f=>JSON.parse(readFileSync(root+'/'+f+'.json'));
const {houses}=read('panel');
function changed(house,tasks){
 const selected=id=>{
  const task=tasks.find(t=>t.brief===id);
  return task.trials.find(t=>t.slot===task.portfolio[0]);
 };
 const l=selected('light'),p=selected('private'),m=selected('modern'),c=selected('classic');
 return {physical:Boolean(l&&p&&windowChange(house,l,p)),style:Boolean(m&&c&&plasticChange(m,c))};
}
const out={};
for(const house of houses){
 const doc=read('raw/'+house.id);
 const groups=Map.groupBy(doc.tasks,t=>t.method);
 out[house.id]=Object.fromEntries([...groups].map(([m,tasks])=>[m,changed(house,tasks)]));
}
console.log(JSON.stringify(out));
