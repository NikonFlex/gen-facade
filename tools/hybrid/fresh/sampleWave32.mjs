import assert from 'node:assert/strict';
import {mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {catalog,hash} from './pool32.mjs';
import {search31} from './synth/search31.mjs';

const [site,cards,out,first='1',last='24']=process.argv.slice(2);
if(!out)throw Error('node sampleWave32.mjs SITE31 CARDS OUT [FIRST LAST]');
const lib={...catalog(site),houses:JSON.parse(readFileSync(cards)).cards};
mkdirSync(out,{recursive:true});
for(let style=Number(first);style<=Number(last);style++){
 const options={style,mode:'free',seed:32100,budget:50};
 const {pool,rejected}=await search31(lib,null,options);
 assert.equal(pool.length+rejected.length,options.budget);
 const data={cards:hash(lib.houses),options,pool,rejected};
 writeFileSync(out+'/'+style+'.json',JSON.stringify(data)+'\n');
 console.log(style,pool.length);
}
