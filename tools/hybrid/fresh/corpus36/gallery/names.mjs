export const names={bar:'Прямоугольник',wing:'Г-образный',court:'П-образный',t:'Т-образный',bay:'Эркер',annex:'Пристройка'};
export const size=r=>[r.width,r.depth].map(v=>v.toLocaleString('ru-RU')).join(' × ')+' м';
