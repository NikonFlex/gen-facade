import {details,replay} from './workshop.mjs';
import {palettes} from './drawing.mjs';

export function realize(rows,options,record){
 if(Object.keys(record).sort().join()!=='changes,palette,profile')throw Error('Неизвестный состав записи');
 if(typeof record.palette!=='string'||!Object.hasOwn(palettes,record.palette)||!['wide','flat','bare'].includes(record.profile))throw Error('Неизвестная отделка');
 if(!Array.isArray(record.changes)||record.changes.length>500)throw Error('Допустимо до 500 правок');
 return details(replay(rows,options,record.changes),record.profile);
}
export function capture(source,rows,record){
 const {key,hash,options,author,url}=source;
 const generated=realize(rows,options,record);
 const out={version:1,unit:'m',key,hash,options,record,rows:generated.rows,skips:generated.skips};
 if(author)Object.assign(out,{author,url});
 return structuredClone(out);
}
function canonical(o){
 if(Array.isArray(o))return o.map(canonical);
 if(o&&typeof o==='object')return Object.fromEntries(Object.keys(o).sort().map(k=>[k,canonical(o[k])]));
 return o;
}
export function restore(source,rows,file){
 const rebuilt=capture(source,rows,file.record);
 if(JSON.stringify(canonical(rebuilt))!==JSON.stringify(canonical(file)))throw Error('План или результат отличается. Проект не загружен.');
 return structuredClone(file.record);
}
export async function fetchPlan(projects,key,options){
 if(!Object.hasOwn(projects,key)||!['given','blind'].includes(options.mode))throw Error('Неизвестный план');
 const {hash,author,url}=projects[key];
 const response=await fetch(`workshop/${key}-${options.mode}.json`);
 if(!response.ok)throw Error('План недоступен');
 const bytes=await response.arrayBuffer();
 const digest=await crypto.subtle.digest('SHA-256',bytes);
 const sum=[...new Uint8Array(digest)].map(n=>n.toString(16).padStart(2,'0')).join('');
 if(sum!==hash[options.mode])throw Error('Изменилась редакция плана');
 return {source:{key,options,hash:sum,author,url},rows:JSON.parse(new TextDecoder().decode(bytes))};
}
