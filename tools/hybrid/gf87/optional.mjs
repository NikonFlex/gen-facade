import {registerHooks} from 'node:module';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';

// Only used in a separate process. Keep the old evaluator and series intact.
export function windowPermission(source) {
 const change=(from,to)=>{
  assert.equal(source.split(from).length,2,from);
  source=source.replace(from,to);
 };
 change('if (!allowed.has(key))',"if (key !== 'fixed' && !allowed.has(key))");
 change("const fixedChanged = job === 'garden' && !same","const fixedChanged = !same");
 change('evaluate(ctx, project, JOB_FAMILIES[job])',
  "evaluate(ctx, project, same(project.input.fixed, ctx.project.input.fixed) ? JOB_FAMILIES[job] : [...JOB_FAMILIES[job], 'window'])");
 return source;
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url) {
 const target=new URL('../gf82/inspect.mjs',import.meta.url).href;
 registerHooks({load(url,ctx,next) {
  const mod=next(url,ctx);
  return url===target?{...mod,source:windowPermission(Buffer.from(mod.source).toString())}:mod;
 }});
 const {main}=await import('./run.mjs');
 main(true,process.argv.slice(2));
}
