import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {load} from '../world33/cases.mjs';
import {sheet} from '../synth/core.mjs';
import {hash} from '../pool32.mjs';
import {link25} from '../synth/project25.mjs';
import {checkRelease,inspect} from './candidate.mjs';

const [site,work]=process.argv.slice(2);
const {lib}=load(site);
const target=work+'/site';
const read=file=>JSON.parse(readFileSync(file));
const rows=read(work+'/choices.json'),cards=read(target+'/projects.json');
const report=read(target+'/report.json');
checkRelease(rows,report.config);
assert.deepEqual(cards.map(c=>c.id),report.methods.D.ids);
const stringify=data=>JSON.stringify(data,(_,v)=>{
 if(typeof v==='number')assert.ok(Number.isFinite(v));
 return v;
});

function save(expected,card){
 const {id,style,project}=expected;
 assert.equal(id,card.id);
 assert.equal(card.href,'studio/'+link25(project));
 assert.equal(card.hash,hash(project));
 const {row,observed}=inspect(lib,project,style,id);
 assert.deepEqual(row,expected);
 assert.equal(observed.house.openings,card.openings);
 assert.deepEqual(observed.house.applied,card.applied);
 assert.equal(observed.neighbours.length,card.neighbours);
 assert.equal(observed.garden.style,card.garden);
 const dir=target+'/houses/'+id;
 mkdirSync(dir);
 const write=(name,body)=>writeFileSync(dir+'/'+name,body,{flag:'wx'});
 write('project.json',stringify(project));
 write('sheet.svg',sheet(observed.geometry));
 write('observed.json',stringify(observed));
}
mkdirSync(target+'/houses');
rows.forEach((row,i)=>{
 save(row,cards[i]);
 if((i+1)%24===0)console.log(i+1);
});
