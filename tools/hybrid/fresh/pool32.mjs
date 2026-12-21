import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';

const read=path=>JSON.parse(readFileSync(path));
const versions=read('docs/hybrid/gf32/results.json').versions;
export const hash=value=>createHash('sha256').update(JSON.stringify(value)).digest('hex');
function verify(value,version){
 assert.equal(hash(value),version);
}
export function catalog(site){
 const lib=read(site+'/catalog.json');
 verify(lib,versions.catalog);
 return lib;
}
export function freeSeries(site,style){
 const {options,pool,rejected}=read(site+'/pools/free-'+style+'.json');
 verify({options,pool,rejected},versions[style]);
 return {options,pool,rejected};
}
export function freePool(site,style){
 return freeSeries(site,style).pool;
}
