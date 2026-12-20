// Three r160 BoxGeometry faces +X, -X, +Y, -Y, +Z, -Z. U increases along the walk.
export function wallStart(face,width,depth){
 return [width,2*width+depth,0,0,0,width+depth][face];
}

// Start the SVG at the eaves. Three's V axis points up, SVG's Y points down.
export function wallUV(face,u,v,width,height,depth,sx,sy){
 const distance=wallStart(face,width,depth)+u*(face<2?depth:width);
 return [distance/sx,1-(1-v)*height/sy];
}
