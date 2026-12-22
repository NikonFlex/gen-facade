import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {generate,elevation21} from '../fresh/synth/core.mjs';
import {lib,read} from '../gf88/scan.mjs';
import {fresh,root} from './worker.mjs';
import {menu} from './menu.mjs';

const data=read(root+'fresh-final.json'),old=read(root+'old-final.json');
const example=data.results.find(x=>x.id==='501-h23'&&x.target===10);
assert.deepEqual(example.trace.map(x=>x.code),[109,122,107]);
assert.equal(example.pick,107);
assert.ok(example.trace[1].reason.includes('обзор'));
const item=fresh().find(x=>x.id===example.id);
const {options}=menu(item);
const pictures=[item.project,...example.trace.map(x=>options.get(x.code).project)].map(p=>{
 const h=generate(lib,structuredClone(p.input));
 return h.walls.map(w=>'data:image/svg+xml;base64,'+Buffer.from(elevation21(h,w)).toString('base64'));
});
const key=read(root+'blind/key.json'),votes=read('docs/hybrid/gf811/votes.json');
const pairs=key.map((v,i)=>({...v,vote:votes[i]}));
const frames=Array.from(readFileSync(root+'blind/index.html','utf8').matchAll(/src="(data:image[^"]+)"/g),v=>v[1]);
assert.equal(frames.length,pairs.length*2);
const payload={data:data.stats,old:old.stats,example,pictures,pairs,frames,base:read(root+'rows/'+example.id+'.json').base};
const html=readFileSync(new URL('./show.html',import.meta.url),'utf8').replace('/*payload*/',()=>JSON.stringify(payload).replaceAll('<','\\u003c'));
writeFileSync(root+'index.html',html);
