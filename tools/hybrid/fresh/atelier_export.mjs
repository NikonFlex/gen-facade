import {readFileSync} from 'node:fs';
import {exporter,root} from './glb_export.mjs';
const dir=root+'/handout/atelier';
const {save,finish}=await exporter(dir,'atelier_mesh.mjs');
for(const h of JSON.parse(readFileSync(dir+'/homes.json')))await save(h,h.id);
finish('docs/hybrid/atelier-glb.tsv');
