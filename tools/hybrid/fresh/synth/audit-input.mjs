import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
export const lib=JSON.parse(readFileSync(new URL('./library.json',import.meta.url)));
export const T=await import(pathToFileURL(resolve(process.argv[2]??'tmp/hybrid/fresh/handout/volumes/three.module.js')));
