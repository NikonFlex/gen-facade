import {readFileSync,openSync,writeSync,closeSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {trial,inputFor} from './bench.mjs';
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [, ,catalog,out,start,end]=process.argv;
 const lib=JSON.parse(readFileSync(catalog));
 const fd=openSync(out,'wx');
 for(let i=Number(start);i<Number(end);i++){
  for(const fixed of [0,1]){
   const batch=Array.from({length:5},(_,j)=>trial(lib,inputFor(i,fixed,j)));
   writeSync(fd,JSON.stringify({i,fixed,batch})+'\n');
  }
  if((i+1)%500===0)console.log(i+1,new Date().toISOString());
 }
 closeSync(fd);
}
