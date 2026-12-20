export class Constraint extends Error{}
export function requireRule(ok,msg){if(!ok)throw new Constraint(msg)}
