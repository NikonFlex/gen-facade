import test from 'node:test';
import assert from 'node:assert/strict';
import {project24,projectLink} from '../tools/hybrid/fresh/synth/project24.mjs';

const cards=[{id:'bar-1-0-1',style:1},{id:'cut-2-1-24',style:24}];
test('Ссылка восстанавливает дом, ручной сад, участок, склон и условия сравнения',()=>{
 const state={house:cards[1].id,garden:'0',plot:9,grade:-1,priority:'view',day:355,front:270,view:'top',row:0};
 assert.deepEqual(project24(cards,new URLSearchParams(projectLink(state))),state);
});
test('Чужой ID не подменяет вход генератора, у нового проекта сад автоматический',()=>{
 const state=project24(cards,new URLSearchParams('house=other&garden=8&plot=-1&grade=9'));
 assert.equal(state.house,cards[0].id);
 assert.equal(state.garden,'auto');
 assert.equal(state.plot,0);
 assert.equal(state.grade,0);
 assert.equal(state.row,undefined);
});
