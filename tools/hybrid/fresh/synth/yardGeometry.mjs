// Метры в плоскости XZ сцены. Первое ребро каждого контура выходит на улицу.
export const plots=[
 {name:'Квадрат',ring:[[-8,9],[20,9],[20,-19],[-8,-19]]},
 {name:'Узкий',ring:[[-3,9],[15,9],[15,-24],[-3,-24]]},
 {name:'Широкий',ring:[[-13,9],[25,9],[25,-16],[-13,-16]]},
 {name:'Трапеция',ring:[[-4,9],[16,9],[25,-20],[-11,-20]]},
 {name:'Треугольник',ring:[[-16,9],[28,9],[6,-31]]},
 {name:'Г-образный',ring:[[-13,9],[19,9],[19,-22],[-3,-22],[-3,-5],[-13,-5]]},
 {name:'С боковым вырезом',ring:[[-10,9],[20,9],[20,-19],[-10,-19],[-10,-8],[-3,-8],[-3,0],[-10,0]]},
 {name:'Пятиугольник',ring:[[-6,9],[18,9],[18,-16],[9,-24],[-6,-15]]},
 {name:'Со скошенными углами',ring:[[-5,9],[17,9],[22,4],[22,-11],[15,-18],[-3,-18],[-10,-11],[-10,4]]},
 {name:'Параллелограмм',ring:[[-12,9],[17,9],[25,-20],[-4,-20]]},
];

// Интервал параметра отрезка внутри открытой полосы. Касание разрешено.
function interval(a,b,min,max){
 if(a===b)return min<a&&a<max?[0,1]:[1,0];
 const t=(min-a)/(b-a),u=(max-a)/(b-a);
 return [Math.min(t,u),Math.max(t,u)];
}

export function inside(ring,[left,back,right,front]){
 if(!(left<right&&back<front))return false;
 const x=(left+right)/2,z=(back+front)/2;
 let contained=false;
 for(let i=0;i<ring.length;i++){
  const [a,b]=ring[i],[c,d]=ring[(i+1)%ring.length];
  const [from,to]=interval(a,c,left,right),[start,end]=interval(b,d,back,front);
  // Если граница не заходит внутрь площадки, достаточно проверить её центр.
  if(Math.max(0,from,start)<Math.min(1,to,end))return false;
  if((b>z)!==(d>z)&&x<a+(z-b)*(c-a)/(d-b))contained=!contained;
 }
 return contained;
}

export function overlaps([x,z,u,v],[a,b,c,d],gap=0){
 return x<c+gap&&a<u+gap&&z<d+gap&&b<v+gap;
}
