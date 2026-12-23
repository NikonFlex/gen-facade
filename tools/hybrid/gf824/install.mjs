import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';
import {install} from '../gf821/install.mjs';
import {patchWall} from './wall.mjs';
import {patchShutters} from './shutters.mjs';

// Install last so next() returns the GF8.21 version of the generator.
install();
function input(source){
 const key='Object.hasOwn(lib.defaults,k)';
 assert.equal(source.split(key).length,2);
 return source.replace(key,"(k==='gf824'||"+key+")");
}
const patches=new Map([['core',input],['wall21',patchWall],['trim21',patchShutters]]
 .map(([name,fn])=>[new URL('../fresh/synth/'+name+'.mjs',import.meta.url).href,fn]));
registerHooks({load(url,ctx,next){
 const module=next(url,ctx),patch=patches.get(url);
 return patch ? {...module,source:patch(Buffer.from(module.source).toString())} : module;
}});
