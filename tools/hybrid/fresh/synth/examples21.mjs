// Shared, small inputs for the studio, visual atlas, and export checks.
const groups=[
 [[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 32],{"plan":"bar","deck":"none","seed":23}],
 [[21, 27, 30, 35],{"plan":"bar","deck":"none","profile":"wide"}],
 [[22, 23, 24, 25, 26, 28, 29, 31, 33, 34, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 109, 110, 111, 112, 113, 114, 115, 116, 117, 118, 119, 121, 129, 130, 133, 134, 135, 136, 138, 139, 142, 143, 177, 178, 179, 180, 181, 182, 183],{"plan":"bar","deck":"none","profile":"narrow","seed":23}],
 [[61, 62],{"deck":"none","keep":[{"wall":0,"openings":[{"u":6,"b":0,"t":2.55,"width":1.8,"panes":1,"kind":"entry","variant":"glazed"}]}]}],
 [[74, 86],{"deck":"none"}],
 [[75],{"deck":"none","plan":"court"}],
 [[76],{"deck":"none","grade":-2}],
 [[77],{"deck":"none","entryAt":0.4}],
 [[78],{"deck":"none","site":{"gate":6,"depth":8,"width":1,"gateWidth":1.6}}],
 [[79],{"deck":"terrace","projection":2}],
 [[80],{"deck":"none","floors":1}],
 [[81],{"deck":"none","floors":1,"roof":"gable","ridgeAt":0.54}],
 [[82],{"deck":"none","base":1.8,"grade":20}],
 [[83],{"deck":"none","base":0.18}],
 [[84],{"deck":"terrace","span":4}],
 [[85],{"deck":"none","base":0.9}],
 [[87, 88],{"deck":"none","base":0.45}],
 [[89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100, 101, 102, 105, 140],{}],
 [[103, 104],{"deck":"terrace"}],
 [[107],{"plan":"court","width":12,"depth":10,"deck":"none","grade":0,"decks":[{"wall":3,"across":5,"u":2.1,"floor":1,"span":2.2,"cover":true}]}],
 [[120, 122, 123, 144, 145, 146, 147, 148],{"plan":"bar","deck":"none"}],
 [[127, 128],{"plan":"bar","roof":"flat"}],
 [[137, 141],{"plan":"bar","width":12,"depth":8,"deck":"terrace","canopy":true,"entryAt":0.55,"grade":6,"site":{"depth":9,"gate":4,"width":1.1,"gateWidth":1.6,"mode":"short","eye":1.6,"obstacles":[[4,4.4,6.6,5.9,1.7],[8.2,6.4,10.8,7.6,0.65]]}}],
 [[149, 150, 151, 152, 153, 154, 155, 156, 157, 158, 159, 160, 161, 162, 163, 164, 165, 166, 167, 168, 169, 170, 171, 172, 173, 174],{"site":{"gate":6,"depth":8,"width":1,"gateWidth":1.6}}],
 [[175],{"plan":"bar","width":10,"depth":8,"profile":"narrow","pitch":4,"deck":"none","grade":0,"composition":"legacy","floors":1,"site":{"gate":3.3,"gateWidth":6,"width":1,"depth":8},"seed":1}],
 [[176],{"deck":"none","grade":0,"site":{"gate":3.3,"gateWidth":6,"width":1,"depth":8},"keep":[{"wall":0,"openings":[{"kind":"entry","u":6,"width":1.22,"b":0,"t":2.42,"panes":1}]}]}],
 [[106],{"plan":"bar","grade":0,"deck":"none","width":16,"depth":10,"decks":[{"wall":1,"u":7,"span":3,"projection":1.6,"floor":2},{"wall":2,"u":3,"span":3,"projection":1.3,"floor":2}]}],
 [[108],{"plan":"bar","grade":0,"deck":"none","width":16,"depth":10,"decks":[{"wall":2,"u":3,"span":3,"projection":1.6,"floor":1},{"wall":2,"u":12,"span":3,"projection":1.6,"floor":2}],"fixed":[[{"kind":"entry","u":8,"width":1.22,"b":0,"t":2.42,"panes":1}],[],[{"kind":"exit","u":3,"width":1.22,"b":0,"t":2.42,"panes":1},{"kind":"exit","u":12,"width":1.22,"b":3.2,"t":5.62,"panes":1}],[]]}],
 [[124, 125, 126, 131],{"plan":"bar","width":10,"depth":8,"deck":"none","roof":"gable","rise":4}],
 [[132],{"plan":"bar","width":10,"depth":8,"deck":"none","roof":"flat"}],
];
export const examples21=new Map(groups.flatMap(([ids,c])=>ids.map(id=>[id,c])));
export function example21(id){
 if(!examples21.has(id))throw Error('Нет проверенного примера '+id);
 const decor={required:[id]};
 if(id===147||id===148)Object.assign(decor,{items:[133,144,145],kelvin:2700,intensity:2});
 if([18,19,45,46,47,48].includes(id))decor.color='#345a62';
 if([109,110,113,115,121,127,129,130].includes(id))decor.color='#ac8356';
 return {...structuredClone(examples21.get(id)),decor};
}

// Keep the same lit windows, fixture and sky for the two lighting controls.
export function reference21(id){
 const input=example21(id);
 if(id===147)input.decor.kelvin=6500;
 else if(id===148)input.decor.intensity=.1;
 else input.decor=null;
 return input;
}
