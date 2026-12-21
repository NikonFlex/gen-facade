import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { collect } from '../tools/hybrid/fresh/synth/gallery21.mjs';
import { profiles21, variants21 } from '../tools/hybrid/fresh/synth/styles21.mjs';

const read = name => readFileSync(new URL('../docs/hybrid/gf21/styles' + name, import.meta.url), 'utf8');
const range = n => Array.from({length: n}, (_, i) => i + 1);
const [header, ...rows] = read('.tsv').trimEnd().split('\n').map(line => line.split('\t'));
const report = read('.md');
const cards = report.split('## Совместимость')[0].split(/^### (\d+)\. /m);
const ids = range(24);

function checkRecipe(recipe) {
  assert.deepEqual(Object.keys(recipe).sort(), ['id', 'items', 'label']);
  assert.ok(ids.includes(recipe.id) && recipe.label.trim() && recipe.items.length);
  assert.deepEqual(recipe.items, [...new Set(recipe.items)].sort((a, b) => a - b));
  for (const n of recipe.items) assert.ok(Number.isInteger(n) && n >= 1 && n <= 183);
  assert.ok(!recipe.items.includes(125) || !recipe.items.includes(126));
}

test('gf837: 183 позиции, 24 направления, отдельный условный запрет', () => {
  assert.deepEqual(header, ['item', 'label', 'G', ...ids.map(String)]);
  assert.deepEqual(rows.map(row => +row[0]), range(183));
  for (const [item, label, guard, ...states] of rows) {
    assert.ok(label && guard.length > 10, item);
    assert.equal(states.length, ids.length);
    for (const state of states) assert.match(state, /^[EVH?]$/);
  }
});

test('Основной рецепт точно соответствует E, основания привязаны к номеру', () => {
  assert.deepEqual(profiles21.map(p => p.id), ids);
  assert.equal(cards.length, 49);
  for (const p of profiles21) {
    checkRecipe(p);
    const card = cards[2 * p.id];
    assert.equal(cards[2 * p.id - 1], String(p.id));
    assert.equal(card.split('\n')[0], p.label);
    assert.match(card, /\]\(https:\/\/[^\s)]+\)/);
    assert.deepEqual(p.items, rows.filter(row => row[p.id + 2] === 'E').map(row => +row[0]));
  }
});

test('Отдельные рецепты не смешивают варианты и не повышают H или ? до E', () => {
  const keys = new Set();
  for (const v of variants21) {
    checkRecipe(v);
    keys.add([v.id, v.label].join('/'));
    assert.ok(cards[2 * v.id].includes(v.label));
    assert.ok(v.items.every(n => ['E', 'V'].includes(rows[n - 1][2 + v.id])));
    assert.notDeepEqual(v.items, profiles21[v.id - 1].items);
  }
  assert.equal(keys.size, variants21.length);
  for (const id of ids) {
    const used = variants21.filter(v => v.id === id).flatMap(v => v.items);
    for (const row of rows) if (row[id + 2] === 'V') assert.ok(used.includes(+row[0]));
  }
});

test('Для каждого E, V и H номер указан в тексте соответствующей карточки', () => {
  for (const id of ids) {
    const body = cards[2 * id].replace(/https:\/\/[^)]+/g, '');
    const numbers = new Set(body.match(/\d+/g));
    for (const row of rows) {
      if (row[id + 2] !== '?') assert.ok(numbers.has(row[0]), `№${id}, позиция ${row[0]}`);
    }
  }
});

test('Итоговая строка охвата совпадает с матрицей, совпадения наборов видны', () => {
  const cells = rows.flatMap(row => row.slice(3));
  const counts = ['E', 'V', 'H', '?'].map(s => cells.filter(c => c === s).length);
  const coverage = ['E', 'EV'].map(s => rows.filter(row => row.slice(3).some(c => s.includes(c))).length);
  const summary = [rows.length, ...counts, ...coverage].join(' | ');
  assert.ok(report.includes(`| Всего | ${summary} |`));
  const distinct = list => new Set(list.map(p => p.items.join(','))).size;
  assert.equal(distinct(profiles21), profiles21.length);
  assert.equal(distinct([...profiles21, ...variants21]), profiles21.length + variants21.length);
});

test('Хай-тек и барнхаус различаются на одном доме галереи после пропуска фонаря', () => {
  const lib = JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json', import.meta.url)));
  lib.materials = {slats: {}};
  lib.themes = [{colors: {main: '#eeeeee', trim: '#222222', accent: '#996633',
    roof: '#444444', plinth: '#777777'}, accent_trim: '#885522'}];
  const styles = [profiles21[1], profiles21[3]].map(({id, label, items}) =>
    ({name: label, source: 'gf#837 · ' + id, items}));
  const {cards} = collect({...lib, gallery21: {styles}}, {limit: 2});
  assert.deepEqual(cards.map(c => c.style?.name), ['Хай-тек', 'Барнхаус']);
  const [tech, barn] = cards;
  assert.equal(tech.geometry, barn.geometry);
  assert.notEqual(tech.view, barn.view);
  assert.deepEqual(tech.ids, [30]);
  assert.deepEqual(barn.ids, [30, 36]);
  for (const card of cards) assert.ok(card.skips.some(s => s.id === 132 && s.reason));
});

test('Различаем описание, аналогию и пробел даже у соседних направлений', () => {
  const state = (style, item) => rows[item - 1][style + 2];
  assert.equal(state(2, 24), 'H');
  assert.equal(state(4, 36), 'E');
  assert.equal(state(4, 124), 'H');
  assert.equal(state(10, 29), 'E');
  assert.equal(state(10, 106), 'E');
  assert.equal(state(21, 105), 'E');
  assert.equal(state(22, 105), 'H');
  assert.equal(state(17, 49), '?');
  assert.equal(state(19, 125), 'E');
  assert.equal(state(19, 126), 'V');
  assert.equal(state(20, 183), '?');
});

test('Уточнения по фото и обмерам не теряются при сведении названий', () => {
  const has = (id, item) => profiles21[id - 1].items.includes(item);
  assert.ok(has(8, 54) && has(8, 110));
  assert.ok(has(9, 4) && has(9, 29));
  assert.ok(has(11, 117) && !has(23, 117));
  assert.ok(has(23, 29) && has(23, 70));
  assert.ok(has(14, 31) && has(14, 42) && has(14, 127));
  assert.ok(has(17, 37));
  assert.ok(has(4, 132) && has(2, 132));
  assert.ok(has(5, 140) && has(5, 144));
  assert.ok(has(20, 175) && has(20, 117));
});
