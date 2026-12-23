(() => {
  const {houses,codes,labels}=globalThis.GF37;
  const el=id=>document.getElementById(id);
  const title=id=>'№'+id+' · '+labels.decor[id].label;
  const code=el('code'), witness=el('witness');
  el('description').textContent='На '+houses.length+' архивных домах применено '+codes.length+
    ' видов деталей. Выберите деталь, чтобы найти дом с ней. Для осмотра со всех сторон откройте 3D.';
  for(const id of codes)code.add(new Option(title(id),id));
  function display(){
    const {id,applied,project,style}=houses.find(h=>h.id===witness.value);
    const c=project.input;
    el('open-studio').href='studio/index.html#gf25='+encodeURIComponent(JSON.stringify(project));
    el('sheet').href='reference/'+id+'.svg';
    el('sheet').firstElementChild.src=el('sheet').href;
    el('composition').textContent=[labels.styles[style],labels.roofs[c.roof],
      labels.materials[c.material]||c.material,labels.finishes[c.finish]].join(' · ');
    el('features').replaceChildren();
    for(const n of applied){
      const button=document.createElement('button');
      button.className='seg-btn';
      button.textContent=title(n);
      button.setAttribute('aria-pressed',String(n===Number(code.value)));
      button.onclick=()=>{code.value=String(n);showExamples()};
      el('features').appendChild(button);
    }
  }
  function showExamples(){
    const current=witness.value;
    witness.replaceChildren();
    for(const h of houses.filter(h=>h.applied.includes(Number(code.value)))){
      witness.add(new Option(h.id+' · '+labels.styles[h.style],h.id,false,h.id===current));
    }
    display();
  }
  code.onchange=showExamples;
  witness.onchange=display;
  showExamples();
})();
