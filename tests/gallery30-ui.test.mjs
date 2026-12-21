import assert from 'node:assert/strict';
import test from 'node:test';
import { filterProjects, filterOptions, describe } from '../tools/hybrid/fresh/gallery30/gallery.mjs';

// openspec/specs/evaluation — Дом с участком из витрины
const projects = Array.from({ length: 120 }, (_, i) => {
  const style = Math.floor(i / 5);
  return {
    id: String(i), style, label: 'Профиль ' + style, plan: 'Прямоугольник',
    floors: 1 + i % 2, roof: 'Вальмовая', width: 9.5, depth: 10,
    material: 'Кирпич', plot: 'Посёлок', garden: 'Сад', grade: i % 3 - 1,
    openings: 12, href: '../studio/?id=' + i, image: './images/' + i + '.webp',
  };
});

test('24 профиля по 5 исходных ссылок на проекты и превью', () => {
  const styles = filterOptions(projects, 'style');
  assert.equal(styles.size, 24);
  for (const [value, label] of styles) {
    const group = filterProjects(projects, { style: value });
    assert.equal(group.length, 5);
    assert.deepEqual(group, projects.filter(p => p.label === label));
  }
});

test('фильтры совместны, нулевые значения активны, сброс возвращает все дома', () => {
  const filters = { style: '0', grade: '0', floors: '1', roof: '' };
  assert.deepEqual(filterProjects(projects, filters), [projects[4]]);
  for (const key of ['roof', 'plan', 'material', 'plot', 'garden']) {
    assert.deepEqual(filterProjects(projects, { ...filters, [key]: 'Другое' }), []);
  }
  assert.deepEqual(filterProjects(projects, {}), projects);
});

test('русская запись размеров, этажей и рельефа', () => {
  assert.match(describe(projects[0]), /9,5 × 10 м · 1 этаж$/);
  assert.match(describe(projects[1]), /2 этажа$/);
  assert.equal(filterOptions(projects, 'grade').get('0'), 'Ровный');
});
