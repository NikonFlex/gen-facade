import {requireRule as check} from './rules.mjs';
export const effects21=[120,122,123,144,145,146,147,148];
export const patterns21={tile_roof:'Черепица',metal_roof:'Металл',shingle_roof:'Гонт'};
export const modes21={
 day:{sky:'#dce7ea',sun:2.25,ambient:1.8},
 evening:{sky:'#9a95aa',sun:.75,ambient:.78},
 night:{sky:'#202c45',sun:.17,ambient:.32}
};
// Visual presets, not a calibrated illuminant or a daylight estimate.
export const lamps21={2700:'#ffba76',3000:'#ffda96',4000:'#ffedcd',5000:'#fff6e8',6500:'#eff6ff'};
export function validateAppearance(d){
 if(Object.hasOwn(d,'roofPattern'))check(typeof d.roofPattern==='string'&&Object.hasOwn(patterns21,d.roofPattern),'Нет такого покрытия кровли');
 if(Object.hasOwn(d,'kelvin'))check(Number.isInteger(d.kelvin)&&Object.hasOwn(lamps21,d.kelvin),'Неизвестная температура источника');
 if(Object.hasOwn(d,'intensity'))check(Number.isFinite(d.intensity)&&d.intensity>=0&&d.intensity<=3,'Интенсивность от 0 до 3');
}
export function applyEffect(ctx,id,reason){
 const {d,log,effects:e}=ctx;
 if(!reason){
  if(id===122||id===123){
   if(ctx.h.roofVariant!==id)reason='Проверьте форму крыши, излом, пристройки и привязку конька';
   else e.roofVariant=id;
  }
  if(id===120)e.roofPattern=d.roofPattern??'tile_roof';
  if(id===144)e.windows=true;
  if(id===145||id===146){
   if(e.time)reason='Уже выбран режим освещения';
   else e.time=id===145?'evening':'night';
  }
  if(id===147)e.kelvin=d.kelvin??3000;
  if(id===148)e.intensity=d.intensity??1;
 }
 check(!reason||!d.required.includes(id),'Деталь '+id+' · '+reason);
 log.push({id,wall:null,status:reason?'skip':'applied',reason:reason||'Параметр сцены',count:reason?0:1});
}
export function lamp21(h){
 const e=h.decor?.effects;
 return {color:lamps21[e?.kelvin??3000],power:e?.intensity??(e?.time||e?.windows?1:0)};
}
export function roofTile(h,lib){
 const name=h.decor.effects.roofPattern;
 if(!name||!lib.materials)return;
 const m=lib.materials[name];
 check(m?.svg,'В каталоге нет рисунка кровли '+name);
 const length=key=>Number(m.svg.match(new RegExp(key+'="([0-9.]+)"'))?.[1])*.01;
 const width=length('width'),height=length('height');
 check(width>0&&height>0,'Неверный размер рисунка кровли');
 const svg=m.svg.replace(/id="[^"]+"/,'id="roof21"').replaceAll(m.color,h.colors.roof);
 h.decor.tile={name,width,height,svg};
}
export function swatch21(tile){
 return '<g data-gf21-pattern="'+tile.name+'"><defs>'+tile.svg+'</defs><rect x=".5" y=".2" width="2" height=".65" fill="url(#roof21)"/>'+
  '<text x="2.7" y=".65" font-family="sans-serif" font-size=".28">Кровля · '+patterns21[tile.name]+'</text></g>';
}
export async function roofMap21(T,loader,mesh,tile){
 const {width:w,height:b}=tile;
 const svg='<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" preserveAspectRatio="none" viewBox="0 0 '+w+' '+b+'"><defs>'+tile.svg+'</defs><rect width="100%" height="100%" fill="url(#roof21)"/></svg>';
 const tex=await loader.loadAsync('data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg));
 tex.wrapS=tex.wrapT=T.RepeatWrapping;
 tex.colorSpace=T.SRGBColorSpace;
 const pos=mesh.geometry.getAttribute('position'),uv=[];
 for(let i=0;i<pos.count;i++)uv.push(pos.getX(i)/w,pos.getZ(i)/b);
 mesh.geometry.setAttribute('uv',new T.Float32BufferAttribute(uv,2));
 mesh.material.color.set('#ffffff');mesh.material.map=tex;
 mesh.name='gf-roof';mesh.userData.roofPattern=tile.name;
}
