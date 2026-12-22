import test from 'node:test';
import assert from 'node:assert/strict';
import {fitBoards} from '../tools/hybrid/gf820/seam.mjs';

test('restore only verified regular seams and reject shifted leaves',()=>{
 const boards=[.5,.6,.7,.8,.9,2.2,2.3,2.4,2.5,2.6].map(x=>
  ({points:[[x,1],[x+.096,1],[x+.096,2],[x,2]]}));
 const o={u:1.6,width:1};
 assert(fitBoards(o,boards,1));
 assert(!fitBoards(o,boards,.75));
 assert(!fitBoards({...o,u:1.601},boards,1));
 assert(!fitBoards(o,boards.slice(1),1));
 boards[2].points[0][0]+=.001;
 boards[2].points[3][0]+=.001;
 assert(!fitBoards(o,boards,1));
});
