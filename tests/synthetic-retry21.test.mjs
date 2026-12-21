import {test,assert} from './gf21-fixtures.mjs';
import {unresolved,probes} from '../tools/hybrid/fresh/retry21.mjs';

test('пропуск на трёх входах, конфликт и совместное применение',()=>{
 assert.deepEqual(unresolved('1\t129\tff3\t100\n2\t232\t771\n3\taaa\n'),[[1,2],[1,4],[3,4]]);
 assert.throws(()=>unresolved('1\t00X\n'));
 assert.throws(()=>unresolved('1\t777\n2\t777\n'));
});
test('сохраняем исходную опору гаража и снимаем одиночное требование',()=>{
 const rows=probes(60,175);
 assert.equal(rows.length,6);
 assert.equal(rows[0].seed,1);
 assert.deepEqual(rows[1].decor,{items:[175,60],density:4});
});
test('одно назначение ограничено стеной, недоступный узел не заменён выдуманной опорой',async()=>{
 const {separate}=await import('../tools/hybrid/fresh/retry21.mjs');
 const row=separate(37,38);
 assert.equal(row.trials.length,6);
 assert.equal(row.wall,0);
 assert.equal(row.split.bits&3,3);
 assert.equal(row.split.bits&4,0);
 assert.equal(separate(60,68).split,undefined);
});
