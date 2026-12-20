function polygon(points,fill,stroke,width,dash=''){
 return '<polygon points="'+points.map(p=>p.join(',')).join(' ')+'" fill="'+fill+'" stroke="'+stroke+'" stroke-width="'+width+'" stroke-dasharray="'+dash+'"/>';
}
export function elevation(r,v,options){
 const l=r.length;
 const wall=polygon([[0,0],[l,0],[l,r.edge],[l/2,r.peak],[0,r.edge]],'#f6f5f0','#7e938c',.035);
 const doors=r.doors.map(o=>'<rect x="'+(o.offset-o.width/2)+'" y="0" width="'+o.width+'" height="2" fill="#c89a5588"/>');
 const colors={wide:'#9263ba',flat:'#e69b18',bare:'#bf4232'};
 const trim=options.trim?v.trim.map(o=>polygon(o.points,colors[o.profile]+'4d',colors[o.profile],.035)):[];
 const pred=v.accepted.map(p=>polygon(p,'#149fa24d','#149fa2',.066));
 const sample=r.hint?[polygon(r.hint,'#fdc74966','#bc750d',.045)]:[];
 const truth=(options.frame?r.frames:r.truth).map(p=>polygon(p,'none','#1d3331',.047));
 const bad=options.reject?v.rejected.map(p=>polygon(p,'#ce53351a','#bd4629',.04,'.12 .08')):[];
 return '<g transform="translate(0 '+r.pitch*r.level+')">'+[wall,...doors,...sample,...trim,...pred,...truth,...bad].join('')+'</g>';
}
