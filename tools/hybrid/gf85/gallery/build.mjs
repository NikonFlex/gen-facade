import {copyFileSync,mkdirSync,readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const web='outputs/gf85/web/';
const studio='outputs/gf84/web/studio/index.html';
const html=readFileSync(studio,'utf8');
for(const name of ['gf84Slope','gf84Vent','gf84Tint'])assert.ok(html.includes(name));
mkdirSync(web+'studio',{recursive:true});
copyFileSync(studio,web+'studio/index.html');
for(const f of ['patch.mjs','schema.mjs','state.mjs','viewport.mjs'])
 copyFileSync(new URL('../../gf8/gallery/'+f,import.meta.url),web+f);
for(const f of ['index.html','styles.css','app.mjs','state85.mjs'])
 copyFileSync(new URL(f,import.meta.url),web+f);
