const base={plan:'bar',width:12,depth:9,floors:2,grade:0,deck:'none',roof:'gable',rise:3};
const hip={roof:'hip',gableForm:'compound'};
export const samples30=[
 ['Сдвиг верхнего этажа на 2 м',{upper:[[2,0],[14,0],[14,9],[2,9]]}],
 ['Трапециевидный выступ',{roof:'flat',rise:.4,upper:[[0,0],[12,0],[12,2],[14,3],[14,5],[12,6],[12,9],[0,9]]}],
 ['Крыло и отступ второго этажа',{roof:'hip',wings:[{wall:1,from:2,to:6,depth:3,floors:1,roof:'flat',rise:0}],
  upper:[[1,1],[11,1],[11,8],[1,8]]}],
 ['Один этаж с пристройкой',{width:15,depth:8,floors:1,roof:'flat',rise:.4,points:[[0,0],[1,0],[1,.4],[.8,.4],[.8,1],[0,1]]}],
 ['Вальма над открытым двором',{...hip,plan:'court'}],
 ['Вальма над Г-образным домом',{...hip,plan:'wing'}],
 ['Вальма над эркером',{...hip,plan:'bay'}],
 ['Ломаная мансарда',{fold:.6,breakRun:.3}],
 ['Пересекающиеся щипцы',{gableForm:'cross'}],
 ['Полувальма',{gableForm:'half'}],
].map(([label,params])=>[label,{...base,...params}]);
