import '../gf824/install.mjs';
import {registerHooks} from 'node:module';
import {patchShade} from './shade.mjs';
import {patchPilaster} from './pilaster.mjs';

const patches=new Map([['wall21',patchPilaster],['trim21',patchShade]]
 .map(([name,fn])=>[new URL('../fresh/synth/'+name+'.mjs',import.meta.url).href,fn]));
registerHooks({load(url,ctx,next){
 const module=next(url,ctx),patch=patches.get(url);
 return patch ? {...module,source:patch(Buffer.from(module.source).toString())} : module;
}});
