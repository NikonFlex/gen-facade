import test from 'node:test';
import assert from 'node:assert/strict';
import { build, describe, galleryCase } from '../tools/hybrid/gf826/gallery.mjs';

const PNG_A =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2ioAAAAASUVORK5CYII=';
const PNG_B =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';

test('describe formats old repairs, empty repair.walls, and new repair.link actions in Russian', () => {
  const plain = describe({ ok: true, extra: 0, reason: '', a: 90, repair: null });
  assert.equal(plain.label, 'Обычный монтаж');
  assert.equal(plain.a, 90);

  const linkedOnly = describe({
    ok: true,
    extra: 0,
    reason: '',
    a: 88,
    repair: {
      walls: [],
      link: { walls: [0, 2], shade: true, pilaster: true, anchors: [[0, 1, 57]] },
    },
  });
  assert.match(linkedOnly.label, /Подгонка ламелей и рольставней/);
  assert.match(linkedOnly.label, /Подгонка пилястр/);
  assert.match(linkedOnly.label, /стены 1, 3/);

  const refused = describe({
    ok: false,
    extra: 1,
    reason: 'applied; outlets',
    a: 80,
    repair: { walls: [1], fold: true },
  });
  assert.equal(refused.a, null);
  assert.match(refused.label, /Складные ставни/);
  assert.match(refused.reason, /Потеря исходных деталей/);
  assert.match(refused.reason, /Меньше выпусков водостока/);
});

test('galleryCase reports reachability gain of repair.link over old set and builds valid GF8.26 HTML', () => {
  const baseProj = { version: '2.5', input: { id: 'base' } };
  const doc = {
    id: '621-h01',
    key: '621-h01',
    blocked: {},
    rows: [
      { ok: false, extra: 0, reason: 'applied', a: null, hash: 'h0', repair: null },
      {
        ok: true,
        extra: 0,
        reason: '',
        a: 91,
        hash: 'h1',
        repair: { walls: [], link: { walls: [0], shade: true, pilaster: false, anchors: [[0, 0, 58]] } },
      },
    ],
  };
  const order = { net: [1, 0], rule: [0, 1] };
  const fakeProjectFor = (proj, row) => ({ ...proj, chosen: row.hash });
  const fakeRender = (_id, _oldProj, nextProj) => [
    { wall: 1, old: PNG_A, best: nextProj.chosen === 'h1' ? PNG_B : PNG_A },
  ];

  const item = { id: '621-h01', project: baseProj };
  const gCase = galleryCase(item, doc, order, fakeRender, fakeProjectFor);

  assert.equal(gCase.id, '621-h01');
  assert.equal(gCase.possible, true);
  assert.equal(gCase.net.length, 1);
  assert.equal(gCase.rule.length, 2);
  assert.equal(gCase.walls[0].net, PNG_B);
  assert.equal(gCase.walls[0].rule, PNG_A);
  assert.ok(
    gCase.issues.some((t) => /прежн/i.test(t) && /подгонка/i.test(t)),
    `Expected reachability diff note in issues: ${gCase.issues}`
  );

  const html = build({ cases: [gCase] });
  assert.match(html, /GF8\.26/);
  assert.doesNotMatch(html, /GF8\.25/);
  assert.match(html, /сохранение деталей при расширении окон/i);
  assert.match(html, /минимум.*сторонних правок/i);
  assert.match(html, /id="house"/);
  assert.match(html, /621-h01/);
});

test('attach matched reasons and open a newly feasible home first', async()=>{
 const {annotate}=await import('../tools/hybrid/gf826/gallery.mjs');
 const c={id:'621-h10',issues:[],possible:true};
 const rows=[{ok:false,reason:'Изменился состав прежнего декора'},{ok:true,reason:'',repair:{link:{}}}];
 const detail=[{index:0,reason:rows[0].reason,lost:[{wall:5,label:'Пилястры'}],added:[]},{index:1,reason:''}];
 const a=annotate(c,rows,detail);
 assert.equal(a.gain,true);
 assert.match(a.issues.join(' '),/Пилястры.*стена 5/);
 assert.throws(()=>annotate(c,rows,detail.toReversed()));
});
