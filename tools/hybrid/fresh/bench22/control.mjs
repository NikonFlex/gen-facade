import {generate,elevation21} from '../synth/core.mjs';
import {checkGeometry,checkLog,checkSVG,checkPrisms,checkOpenings} from './verify.mjs';
import {readFileSync} from 'node:fs';
const lib=JSON.parse(readFileSync(process.argv[2]));
import assert from 'node:assert/strict';
const input={plan:'bar',roof:'gable',width:14,depth:7,rise:3.9,deck:'terrace',decor:{items:[50,92,109,110,125]}};
const h=generate(lib,input),w=h.walls[0],a=elevation21(h,w);
const mutate=fn=>{const c=structuredClone(h);fn(c);return c};
function catches(fn,pattern){assert.throws(fn,pattern);console.log('PASS',pattern.source)}
checkGeometry(h,input);
catches(()=>checkOpenings(mutate(c=>c.walls[0].openings[0].u=c.walls[0].openings[1].u),input),/opening overlap/);
const fixed=h.walls.map(w=>w.openings);
catches(()=>checkOpenings(mutate(c=>c.walls[0].openings[0].u+=.001),{...input,fixed}),/fixed/);
catches(()=>checkPrisms(mutate(c=>c.decor.parts.push({...c.decor.parts[0],id:777,key:'broken'}))),/3D overlap/);
catches(()=>checkSVG(h,a.replace('data-gf21="','data-bad="'),0),/SVG mapping/);
catches(()=>checkSVG(h,a.replace(/(data-gf21="[^"]+"><polygon points=")[^,]+/,'$1-77'),0),/SVG/);
catches(()=>checkLog(mutate(c=>c.decor.log[0].count++)),/count/);
catches(()=>checkLog(mutate(c=>{c.decor.parts=[];delete c.decor.rooftop})),/empty/);
