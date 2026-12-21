import {readFileSync,copyFileSync,mkdirSync} from 'node:fs';
import {dirname,join,relative} from 'node:path';
import {fileURLToPath} from 'node:url';

const [catalog,out]=process.argv.slice(2);
const root=fileURLToPath(new URL('../',import.meta.url));
const seen=new Set();
function copy(path){
 if(seen.has(path))return;
 seen.add(path);
 const name=relative(root,path);
 if(name.startsWith('..'))throw Error(name);
 mkdirSync(dirname(join(out,name)),{recursive:true});
 copyFileSync(path,join(out,name));
 const source=readFileSync(path,'utf8');
 for(const [,dependency] of source.matchAll(/from\s*['"](\.[^'"]+\.mjs)['"]/g)){
  copy(join(dirname(path),dependency));
 }
}
for(const name of ['bench22/bench.mjs','synth/core.mjs','synth/styles21.mjs'])copy(join(root,name));
copyFileSync(catalog,join(out,'catalog.json'));
copyFileSync(join(root,'bench22/lab.html'),join(out,'index.html'));
