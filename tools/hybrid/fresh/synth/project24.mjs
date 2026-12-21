import {plots,styles} from './yard.mjs';

export function project24(cards,q){
 const pick=(key,values)=>values.find(v=>String(v)===q.get(key))??values[0];
 const row=Number(q.get('row'));
 return {
  house:pick('house',cards.map(c=>c.id)),garden:pick('garden',['auto',...styles.map((_,i)=>String(i))]),
  plot:pick('plot',plots.map((_,i)=>i)),grade:pick('grade',[0,1,-1]),
  priority:pick('priority',['base','street','path','sun','view']),
  day:pick('day',[172,80,355]),front:pick('front',[0,90,180,270]),view:pick('view',['front','top','back']),
  row:q.has('row')&&Number.isInteger(row)&&row>=0?row:undefined
 };
}
export function projectLink(state){
 return '?'+new URLSearchParams(Object.entries(state).filter(([,v])=>v!==undefined));
}

// A card always supplies the complete saved input, including fixed openings and keep.
export function setupProject($,cards,plans,state,card,change,showSheets){
 document.body.classList.add('integrated');
 document.title='GenFacade 2.4 · Дом и сад';
 $('edition').textContent='GenFacade   /   2.4';
 $('intro').hidden=$('styleLabel').hidden=true;
 for(const id of ['house','facades','garden','suggestion'])$(id).hidden=false;
 $('plotLabel').textContent='Участок и сад';
 $('next').textContent='Другой проект →';
 const add=(id,text,value)=>$(id).add(new Option(text,value));
 for(const [id,label] of new Map(cards.map(c=>[c.style,c.label])))add('architecture',label,id);
 for(const id of new Set(cards.map(c=>c.input.plan)))add('shape',plans[id].name,id);
 add('garden','Авто · '+styles[change.recommended].name,'auto');
 styles.forEach((s,i)=>add('garden',s.name,i));
 const controls={architecture:card.style,shape:card.input.plan,floors:card.input.floors,lock:Number(card.locked)};
 for(const [key,value] of Object.entries(controls)){
  $(key).value=value;
  $(key).onchange=()=>{
   const house=cards.find(c=>c.style===+$('architecture').value&&c.input.plan===$('shape').value&&
    c.input.floors===+$('floors').value&&Number(c.locked)===+$('lock').value);
   change.house(house.id,state.plot);
  };
 }
 $('slope').value=state.grade;
 $('garden').value=state.garden;
 $('season').value=state.day;
 $('bearing').value=state.front;
 $('priority').value=state.priority;
 $('facades').onclick=showSheets;
 $('next').onclick=()=>{
  const others=cards.filter(c=>c!==card);
  change.house(others[Math.floor(Math.random()*others.length)].id,Math.floor(Math.random()*plots.length));
 };
}
