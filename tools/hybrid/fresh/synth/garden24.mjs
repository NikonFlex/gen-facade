import {styles} from './yardGarden.mjs';

// Авторские сочетания для показа. Основания и границы — docs/hybrid/garden24.md.
const suggestions=[
 [[1,2,12],'modern','стриженые изгороди подчеркнут прямые линии дома'],
 [[3],'japanese','камни и пруд смягчат геометрию фасада'],
 [[4,7,8,19],'woodland','опушка даст фон для силуэта дома'],
 [[5,6],'nordic','валуны и хвойные поддержат северный мотив'],
 [[9,15,17,22],'english','цветники выделят подход к крыльцу'],
 [[10,18],'dacha','грядки и теплица поддержат образ сельского дома'],
 [[11,13,14,16],'english','парные цветники подчеркнут ось входа'],
 [[20],'woodland','открытая поляна подчеркнёт горизонтали дома'],
 [[21,23,24],'mediterranean','кашпо и кипарисы обрамят дорожку']
];

export function recommendGarden(profileId){
 const match=suggestions.find(([ids])=>ids.includes(profileId));
 if(!match)throw new RangeError('Неизвестный профиль дома');
 const [,retreat,idea]=match;
 const index=styles.findIndex(style=>style.retreat===retreat);
 if(index<0)throw new RangeError('Профиль сада отсутствует в каталоге');
 return {index,reason:'Гипотеза — '+idea+'.'};
}
