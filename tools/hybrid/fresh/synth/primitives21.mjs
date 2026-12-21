// Axis intervals in wall-local metres. Points run counterclockwise.
export const rect=(left,right,bottom,top)=>[[left,bottom],[right,bottom],[right,top],[left,top]];
export const hex=value=>typeof value==='string'&&/^#[a-f0-9]{6}$/i.test(value);
export const validScale=s=>Number.isFinite(s)&&s>=.75&&s<=1.25;
export const validPaint=(s,color)=>validScale(s)&&(color==null||hex(color));
