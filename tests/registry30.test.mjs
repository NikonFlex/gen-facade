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
  assert.equal(new Set(data.stages).size,6)
  assert.ok(rows.every(r=>data.stages.includes(r.status)))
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

test('версия E требует применения в серии, отдельно от запроса и примера',()=>{
  const counts={'2.1':91,'2.2':49,'2.3':56,'2.4':56}
  for(const [version,count] of Object.entries(counts)){
    assert.equal(select(rows,{kind:'E',version}).length,count)
  }
  assert.equal(select(rows,{kind:'E',version:'2.4',usage:'Только запрос'}).length,0)
  assert.ok(!get('E4').versions.includes('2.2'))
  const missed=select(rows,{usage:'Только запрос'})
  assert.deepEqual(missed.map(r=>r.id),[49,53,62,70,94,97,98,127,140].map(i=>'E'+i))
  for(const r of missed) assert.match(r.reason,/coverage24.md/)
  assert.match(get('E62').reason,/1,42/)
})

test('опыт 2.4 отделён от приёмки 3.0, исследования привязаны к направлениям',()=>{
  assert.equal(select(rows,{status:'Интегрировано и проверено'}).length,0)
  for(const id of ['I47','S4']) assert.match(get(id).scope,/2.4/)
  for(const id of ['D1','D2','D5']) assert.match(get(id).research,/gf#84[67]/)
  const source=readFileSync('tools/hybrid/fresh/synth/registry30.tsv','utf8')
  for(const line of source.trim().split('\n').slice(1)){
    const [id,,,,,,,,stage]=line.split('\t')
    assert.equal(get('D'+id).status,{partial:'Частично',separate:'Реализовано отдельно'}[stage])
  }
  assert.match(get('D5').basis,/inspect27/)
  for(const r of select(rows,{kind:'D'})) assert.ok(r.basis)
})

import {restoreSelection} from '../docs/hybrid/gf30/registry/filter.mjs'
test('неизвестный хеш открывает направления, внешняя карточка сохраняет отбор',()=>{
  const index=new Map(rows.map(r=>[r.id,r]))
  const bad=restoreSelection(index,new URL('https://example.test/registry/#ZZZ'),{})
  assert.equal(bad.selection.kind,'D')
  assert.equal(bad.record,undefined)
  const url=new URL('https://example.test/registry/?kind=E&version=2.4#I47')
  const result=restoreSelection(index,url,{version:'2.4'})
  assert.deepEqual(result.selection,{kind:'E',version:'2.4'})
  assert.equal(result.record.id,'I47')
  assert.equal(result.outside,true)
})

test('E62 разделяет порог листа и ширину входа, серия остаётся исходной',()=>{
  const door=get('E62')
  assert.match(door.reason,/1,22 м.*1,42 м внутри рамы.*0,07 м.*1,56 м/)
  assert.match(door.reason,/gf28\.md/)
  assert.match(door.history,/0 из 40/)
  assert.equal(door.usage,'Только запрос')
})

test('направления ведут к примерам и разделяют интеграцию и визуальную приёмку',()=>{
  const expected=['shift','compound','secondLight','loggia garage','support','gallery',
    'seams','night equipment','neighbour','neighbour','shift','gallery']
  expected.forEach((names,i)=>{
    const d=get('D'+(i+1))
    assert.ok(d.versions.some(v=>/^2\.(?:[5-9]|10)$/.test(v)),d.id)
    assert.match(d.source,/gf2([5-9]|10)\.md/)
    assert.match(d.trust,/Визуальная приёмка 3\.0 не подтверждена/)
    for(const name of names.split(' ')){
      const href=name==='gallery'?'../gallery/':'../?demo='+name
      assert.ok(d.examples.some(e=>e.href===href&&e.label),d.id+' '+href)
    }
  })
  assert.doesNotMatch(get('D1').basis,/upper отклоняется/)
  assert.match(get('D11').basis,/variants210/)
  assert.match(get('D12').basis,/JSON/)
})

test('опись и дополнения сохраняют ранние источники и учитывают новые проверки',()=>{
  for(const [version,ids] of Object.entries({
    '2.5':'S1 S2 S3 I194','2.6':'I116 I117','2.7':'I67 I81 I96 I196',
    '2.8':'I41 I101 I128 I138 I140 I176','2.9':'I147 I160 I181 I195 S4','2.10':'I180 I192'
  })) for(const id of ids.split(' ')){
    const r=get(id)
    assert.ok(r.versions.includes(version),id)
    assert.match(r.source,new RegExp('gf'+version.replace('.','')+'\\.md'))
    assert.ok(r.basis&&r.limit,id)
    assert.ok(['Частично','Реализовано отдельно'].includes(r.status),id)
  }
  assert.match(get('I116').source,/846/)
  assert.match(get('I41').limit,/перекрыти/)
  assert.match(get('S3').basis,/JSON/)
  assert.match(get('S3').limit,/истори/i)
  assert.ok(get('S3').versions.includes('2.4'))
})
