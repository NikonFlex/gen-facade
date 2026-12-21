import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';

// Сохраняем встроенные модули студии. В комплекте нет реестра и опроса 3.1.
export function studio(site,out){
 const home='<a href="../">Галерея 3.3</a>';
 const html=readFileSync(site+'/index.html','utf8')
  .replace(/(<nav id="nav30">).*?<\/nav>/,'$1'+home+'</nav>')
  .replace(/(<div class="line" id="links21" hidden>).*?<\/div>/,'$1'+home+'</div>');
 assert.equal(html.split(home).length,3);
 writeFileSync(out+'/studio/index.html',html,{flag:'wx'});
}
