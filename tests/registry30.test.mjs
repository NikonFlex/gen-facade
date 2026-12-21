import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {build, select} from '../tools/hybrid/fresh/synth/registry30.mjs'

const read = file => JSON.parse(readFileSync('docs/hybrid/gf30/registry/'+file))
const data = read('registry.json')
const rows = data.rows
const get = id => rows.find(r=>r.id===id)

test('снимок повторяем, ключи полны и разделены по источникам',()=>{
  assert.deepEqual(build(read('usage.json')),data)
  assert.equal(new Set(rows.map(r=>r.id)).size,rows.length)
  for(const [prefix,count] of Object.entries({I:197,E:183,Q:85,D:12})){
    assert.equal(rows.filter(r=>r.id.startsWith(prefix)).length,count)
    for(let i=1;i<=count;i++) assert.ok(get(prefix+i))
  }
  for(const r of rows){
    for(const key of ['name','purpose','geometry','params','where','compatible','limit','source','trust','check'])
      assert.ok(r[key] && r[key]!=='-',r.id+' '+key)
    assert.ok(get('D'+r.dir))
    for(const id of r.links) assert.ok(get(id)?.links.includes(r.id),r.id+' '+id)
  }
  assert.equal(new Set(rows.map(r=>r.status)).size,6)
})

test('связь по смыслу не засчитывается как вариант, вопросы ИЖС отделены от Q001',()=>{
  assert.ok(get('I1').links.includes('E4'))
  assert.match(get('I1').compatible,/варианты E1 E2 E3.*связь E4/)
  assert.match(get('Q1').name,/Окна соседних/)
  assert.match(get('E1').geometry,/косяков/)
  assert.equal(select(rows,{kind:'Q',status:'Исследовано'}).length,46)
  assert.equal(select(rows,{kind:'Q',status:'Частично'}).length,26)
})

test('фильтры пересекаются, отсутствие в журнале не отменяет отдельный пример',()=>{
  assert.equal(select(rows,{usage:'Применён'}).length,56)
  assert.equal(select(rows,{usage:'Только запрос'}).length,9)
  assert.equal(select(rows,{kind:'E',usage:'Нет запроса'}).length,118)
  assert.equal(get('E97').status,'Реализовано отдельно')
  assert.deepEqual(select(rows,{kind:'I',dir:'6',search:'ФАХВЕРК',version:'2.0'}).map(r=>r.id),['I1'])
  assert.deepEqual(select(rows,{kind:'Q',usage:'Применён'}),[])
})

test('все рёбра E → I совпадают с независимой прямой картой',()=>{
  const map=readFileSync('docs/hybrid/gf21/inventory-map.tsv','utf8').trimEnd().split('\n')
  let count=0
  for(const line of map.slice(1)){
    const [id,,name,,inventory]=line.split('\t')
    const r=get('E'+id)
    assert.equal(r.name,name)
    const expected=inventory==='-'?[]:inventory.split(',').map(i=>'I'+i)
    assert.deepEqual(r.links.filter(i=>i.startsWith('I')).sort(),expected.sort())
    count+=expected.length
  }
  assert.equal(count,243)
})
