import {requireRule} from './rules.mjs';
// sRGB (D65) to OKLab, Ottosson 2021 matrices. Nominal paints, before lighting.
export function lab(hex){
 requireRule(typeof hex==='string'&&/^#[a-f0-9]{6}$/i.test(hex),'Зоны отделки · нужен цвет роли');
 const [r,g,b]=hex.slice(1).match(/../g).map(s=>{
  const c=parseInt(s,16)/255;
  return c<=.04045?c/12.92:((c+.055)/1.055)**2.4;
 });
 const l=Math.cbrt(.4122214708*r+.5363325363*g+.0514459929*b);
 const m=Math.cbrt(.2119034982*r+.6806995451*g+.1073969566*b);
 const s=Math.cbrt(.0883024619*r+.2817188376*g+.6299787005*b);
 return [.2104542553*l+.793617785*m-.0040720468*s,1.9779984951*l-2.428592205*m+.4505937099*s,
  .0259040371*l+.7827717662*m-.808675766*s];
}
