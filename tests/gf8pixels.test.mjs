import assert from 'node:assert/strict';
import test from 'node:test';
import {compareSvgsPixels, normalizeSvg, pickFirstChanged, svgSha256} from '../tools/hybrid/gf8/pixels.mjs';

test('normalizeSvg strips comments and metadata before sha256', () => {
 const a = '<svg xmlns="http://www.w3.org/2000/svg"><!--c--><title>T</title><rect width="10" height="10"/></svg>';
 const b = '<svg xmlns="http://www.w3.org/2000/svg"><desc>D</desc><rect width="10" height="10"/></svg>';
 assert.equal(normalizeSvg(a), normalizeSvg(b));
 assert.equal(svgSha256(a), svgSha256(b));
});

test('pickFirstChanged chooses lowest house id with ok && changed', () => {
 const docs = [
  {id: 'h02', rows: [{id: 'a1', family: 'theme', ok: true, changed: true, signals: {}}]},
  {id: 'h01', rows: [{id: 'a1', family: 'theme', ok: false, changed: false, signals: {}}]},
  {id: 'h03', rows: [{id: 'a1', family: 'theme', ok: true, changed: true, signals: {}}]},
 ];
 const picked = pickFirstChanged(docs, ['a1']);
 assert.equal(picked.get('a1').house, 'h02');
});

test('compareSvgsPixels uses rsvg-convert + PIL/numpy with >=8 RGB threshold', () => {
 const svgWhite = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect width="100" height="100" fill="#ffffff"/></svg>';
 const svgNear = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect width="100" height="100" fill="#fafafa"/></svg>';
 const svgHalf = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect width="50" height="100" fill="#000000"/><rect x="50" width="50" height="100" fill="#ffffff"/></svg>';

 const same = compareSvgsPixels(svgWhite, svgWhite, 32, 32);
 assert.equal(same.changedPixels, 0);
 assert.equal(same.fraction, 0);

 // #fafafa differs by 5 (< 8 threshold) in all channels.
 const below = compareSvgsPixels(svgWhite, svgNear, 32, 32);
 assert.equal(below.changedPixels, 0);

 const half = compareSvgsPixels(svgWhite, svgHalf, 32, 32);
 assert.ok(half.changedPixels >= 400 && half.changedPixels <= 600, `got ${half.changedPixels}`);
 assert.ok(half.fraction > 0.4 && half.fraction < 0.6, `got ${half.fraction}`);
});
