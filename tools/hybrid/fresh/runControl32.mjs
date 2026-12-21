import {mkdirSync,writeFileSync} from 'node:fs';
import {freePool,catalog} from './pool32.mjs';
import {study} from './studyControl32.mjs';

const [site,out,start='1',end='24']=process.argv.slice(2);
if(!out)throw Error('node runControl32.mjs SITE31 OUT [FIRST LAST]');
const lib=catalog(site);
mkdirSync(out,{recursive:true});
for(let i=Number(start);i<=Number(end);i++){
 const data=freePool(site,i).map(r=>study(lib,r,i));
 writeFileSync(out+'/'+i+'.json',JSON.stringify(data)+'\n');
 console.log(i,data.length);
}
