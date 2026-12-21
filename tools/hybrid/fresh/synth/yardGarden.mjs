import {gardenObject} from './garden21.mjs';
import {renderDecor21} from './decor21.mjs';
export {gardenSize as sizeOf} from './garden21.mjs';

// Repeating sequences along the entry, behind the terrace and at the boundary.
const profiles=[
 {name:'Скандинавский',ground:'#93a689',path:'#c3c4bc',deck:'#b88d65',accent:'#496660',
  mulch:'#706454',intent:'Берёзы чередуются с хвойными группами, валуны отмечают вход.',
  soft:true,retreat:'nordic',description:'Хвойные и валуны у очага',left:2,step:7.3,regular:false,
  border:[158,156,158],back:[156,158,156],groups:[[151,153,158],[152,151,156]],tints:{dark:'#22504a',leaf:'#42745f',light:'#99b876',stone:'#697a81'}},
 {name:'Минимализм',ground:'#8fa96e',path:'#dbdbd4',deck:'#947b64',accent:'#384342',
  mulch:'#746e66',intent:'Ритм кипарисов вдоль ограды и живая изгородь за шезлонгами.',
  retreat:'modern',description:'Стриженые изгороди и бассейн',left:4,step:9,regular:true,
  border:[156,156,156],back:[157,157],groups:[[155,155,157]],tints:{dark:'#244b32',leaf:'#44743f',light:'#82a35f',brick:'#505251'}},
 {name:'Английский',ground:'#79a259',path:'#bb9072',deck:'#82644a',accent:'#c86085',
  mulch:'#654734',intent:'Парные цветники ведут от калитки к крыльцу.',
  retreat:'english',description:'Цветники и пергола',left:1,step:6.8,regular:false,
  border:[172,173,172],back:[172,157,172],groups:[[154,157,156],[154,156,172]],tints:{dark:'#255531',leaf:'#477934',light:'#8daf51',brick:'#a35541'}},
 {name:'Японский',ground:'#95a36a',path:'#ded5bf',deck:'#704838',accent:'#af402c',
  mulch:'#b49d75',intent:'Островки камней между деревьями повторяют композицию у пруда.',
  soft:true,retreat:'japanese',description:'Пруд и камни',left:3,step:9.4,regular:false,
  border:[158,156,158],back:[158,156,158],groups:[[154,158,156],[152,158,158]],tints:{dark:'#184c3d',leaf:'#963b29',light:'#d6723c',stone:'#605f5a',pale:'#918e81'}},
 {name:'Средиземноморский',ground:'#cfb986',path:'#f1e0bb',deck:'#c7875c',accent:'#9067ba',
  mulch:'#9d795a',intent:'Кашпо вдоль дорожки и парные кипарисы по краям сада.',
  retreat:'mediterranean',description:'Кипарисы и тенистая терраса',left:5,step:6,regular:true,
  border:[173,173,173],back:[173,156,173],groups:[[155,155,156],[155,154,173]],tints:{dark:'#2f5c46',leaf:'#76875a',light:'#aeb876',brick:'#b95836'}},
 {name:'Русская дача',ground:'#99ae5b',path:'#ccb18b',deck:'#ac7548',accent:'#e54930',
  mulch:'#543927',intent:'Грядки у теплицы, цветники перед домом и деревья парами вдоль ограды.',
  retreat:'dacha',description:'Теплица и грядки',left:0,step:6.6,regular:true,
  border:[172,172,172],back:[172,172,172],groups:[[154,154,156],[153,153,172]],tints:{leaf:'#4b842e',light:'#a1bc49',stone:'#865235',soil:'#573526'}},
 {name:'Лесной',ground:'#70835a',path:'#af9876',deck:'#745039',accent:'#bd8b45',
  mulch:'#504430',intent:'Группы разной глубины образуют опушку вокруг открытой поляны.',
  soft:true,retreat:'woodland',description:'Сосны и гамак',left:2,step:5.8,regular:false,
  border:[156,156,156],back:[156,156,156],groups:[[152,151,156,153],[151,152,156,151]],tints:{dark:'#1f4731',leaf:'#386237',light:'#769443',bark:'#553724'}}
];

export const styles=profiles.map(p=>({...p,ids:[...new Set([...p.border,...p.back,...p.groups.flat()])]}));

export function plantParts(h,style,item){
 return gardenObject(h,item,{wood:style.deck,flower:style.accent,...style.tints});
}

export function renderPlants(T,group,h,style,items){
 const parts=items.flatMap((item,i)=>plantParts(h,style,item).map((part,j)=>({
  ...part,wall:0,key:'yard-'+i+'-'+j
 })));
 renderDecor21(T,group,{...h,decor:{parts}});
}
