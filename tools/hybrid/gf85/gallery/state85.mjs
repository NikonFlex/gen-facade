export const directions=['Крыша и вход','Палитра и вход','Свет и сад'];
export const families=['roof','color','garden'];
export const methods={rules:'Правила',solo:'Универсал',team:'Команда',visual:'Команда + CLIP',hybrid:'С подстраховкой'};
export const scales={six:'6 правил',twelve:'12 правил',keep:'12 с защитой пояса'};
export function selection(record,mode) {
 if(Object.hasOwn(methods,mode)) {
  const {g,pick}=record.runs[mode];
  return [g,pick];
 }
 if(!Object.hasOwn(scales,mode))throw Error('Неизвестный метод');
 const {before,after}=record.scales;
 return [record.target,{six:before,twelve:after,keep:record.protectedPick}[mode]];
}
