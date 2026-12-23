import test from 'node:test';
import assert from 'node:assert/strict';
import { build, pickWall, prepare } from '../tools/hybrid/gf825/gallery.mjs';

const PNG_A =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2ioAAAAASUVORK5CYII=';
const PNG_B =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';

function makeData() {
  return {
    cases: [
      {
        id: '611-h01',
        rule: [{ label: 'Окна гостиных +10 см', ok: true, reason: '', extra: 0, a: 90 }],
        net: [{ label: 'Окна гостиных +10 см', ok: true, reason: '', extra: 0, a: 90 }],
        possible: true,
        issues: [],
        walls: [{ wall: 1, old: PNG_A, net: PNG_B, rule: PNG_B }],
      },
      {
        id: '611-h02',
        rule: [
          { label: 'Окна гостиных +10 см', ok: false, reason: 'Недостаточный простенок', extra: 0, a: null },
          { label: 'Согласование на стене 2', ok: true, reason: '', extra: 1, a: 86 },
        ],
        net: [{ label: 'Согласование на стене 2', ok: true, reason: '', extra: 1, a: 86 }],
        possible: true,
        issues: [],
        walls: [
          { wall: 1, old: PNG_A, net: PNG_A, rule: PNG_A },
          { wall: 2, old: PNG_A, net: PNG_B, rule: PNG_A },
        ],
      },
      {
        id: '611-h03',
        rule: [],
        net: [{ label: 'Окна гостиных +10 см', ok: false, reason: 'Потеря света > 5%', extra: 0, a: null }],
        possible: false,
        issues: ['Невозможно расширить без потери света'],
        walls: [{ wall: 1, old: PNG_A, net: PNG_A, rule: PNG_A }],
      },
    ],
  };
}

test('prepare computes 1-try and 2-try summaries, picks first-try divergence case and differing wall', () => {
  const prep = prepare(makeData());
  assert.equal(prep.initial, 1); // 611-h02: net succeeded on 1st try, rule failed on 1st try
  assert.equal(pickWall(makeData().cases[1]), 2); // wall 2 differs between net and rule
  assert.equal(prep.summary.total, 3);
  assert.equal(prep.summary.possible, 2);
  assert.equal(prep.summary.rule1, 1);
  assert.equal(prep.summary.rule2, 2);
  assert.equal(prep.summary.net1, 2);
  assert.equal(prep.summary.net2, 2);
  assert.deepEqual(prep.filters.diff, [1]);
  assert.deepEqual(prep.filters.net_win1, [1]);
  assert.deepEqual(prep.filters.blocked, [2]);
});

test('build generates standalone Russian HTML with #house, 3 .pair img, MLP note, and hash support', () => {
  const html = build(makeData());
  assert.match(html, /GF8\.25/);
  assert.match(html, /MLP/);
  assert.match(html, /до проб/i);
  assert.match(html, /id="house"/);
  assert.match(html, /class="pair"/);
  assert.equal((html.match(/<img alt="">/g) || []).length, 3);
  assert.match(html, /611-h02/);
  assert.doesNotMatch(html, /\/\*PAYLOAD\*\//);
});

test('prepare validates attempt length <= 2, null a on refusal, and 1-based walls', () => {
  const tooMany = makeData();
  tooMany.cases[0].net.push(
    { label: '2', ok: true, reason: '', extra: 0, a: 80 },
    { label: '3', ok: true, reason: '', extra: 0, a: 80 }
  );
  assert.throws(() => prepare(tooMany), /попыт|length|2/i);

  const badA = makeData();
  badA.cases[1].rule[0].a = 50; // must be null when ok=false
  assert.throws(() => prepare(badA), /null|a/i);

  const zeroWall = makeData();
  zeroWall.cases[0].walls[0].wall = 0;
  assert.throws(() => prepare(zeroWall), /стен|wall/i);
});

test('explain limits and count extra windows on each proposal',()=>{
 const html=build(makeData());
 assert(html.includes('В этом наборе решения нет'));
 assert(html.includes('окон вне гостиных')&&html.includes("'+t.extra"));
});
