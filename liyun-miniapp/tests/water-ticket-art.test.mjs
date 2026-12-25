import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { createPaperTicketArtwork } from '../pages/liyun-water/paperTicketArtwork.js';
import { dragon } from '../pages/brand.js';
import { waterReferenceImage } from '../mock/waterCardContent.js';

function sample(status, volume = '18.9 L') {
  return createPaperTicketArtwork({
    ticket: { code: 'SAMPLE-ONLY', serial: 'TY00000001', status },
    store: '澧沄社区送水点 1',
    product: { name: '澧沄天然山泉水', volume },
    status: { issued: '未使用', void: '已作废', redeemed: '已核销' }[status],
  });
}

test('水卡和纸票共用透明白龙，正反面双品牌在同一行且不互相遮挡', () => {
  const board = sample('issued');
  const art = board.views.find(item => item.type === 'image' && item.src === dragon);
  assert.equal(waterReferenceImage('mascot'), dragon);
  const png = readFileSync(new URL('..' + dragon, import.meta.url));
  assert.equal(png[25], 6); // RGBA
  assert.equal(png.readUInt32BE(16) / png.readUInt32BE(20), art.css.width / art.css.height);
  for (const back of [false, true]) {
    const side = board.views.filter(v => (v.css.top >= board.css.height / 2) === back);
    const first = side.find(item => item.text === '天源森泉').css;
    const second = side.find(item => item.text === '澧沄臻品').css;
    assert.equal(first.top, second.top);
    assert.ok(first.left + first.width < second.left);
    if (!back) {
      assert.ok(art.css.left + art.css.width < first.left);
      assert.ok(second.left + second.width < board.css.width * .7);
    }
    const waves = side.find(v => v.src?.endsWith('/waves.png'));
    assert.ok(side.filter(v => v.type === 'text').every(v => v.css.top + v.css.fontSize <= waves.css.top));
  }
});

test('票背右上角保留品牌小程序码和扫码提示，独立于水票核销状态', () => {
  const src = '/pages/liyun-water/static/print/wechat-mini-code.png';
  const png = readFileSync(new URL('..' + src, import.meta.url));
  // The Sketch asset is a generic demo. Pin the code from the branded WeChat export.
  assert.equal(createHash('sha256').update(png).digest('hex'),
    'c6556092c9348321a8474f758f505aec5c01103e6c916b3a9ce72d9fc722acd3');
  for (const status of ['issued', 'redeemed', 'void']) {
    const { views, css } = sample(status);
    const codes = views.filter(v => v.type === 'image' && v.src === src);
    assert.equal(codes.length, 1);
    const code = codes[0].css;
    const caption = views.find(v => v.text === '微信扫码进入小程序').css;
    assert.equal(code.width, code.height);
    assert.equal(code.objectFit, 'contain');
    assert.ok(code.top > css.height / 2 && code.top < css.height * .6);
    assert.ok(code.left > css.width * .75 && code.left + code.width < css.width);
    assert.ok(code.top + code.height < caption.top);
    assert.equal(caption.left + caption.width / 2, code.left + code.width / 2);
    for (const { css: box, text } of views.filter(v => v.type === 'text' && v.css !== caption)) {
      assert.ok(box.left + box.width <= caption.left || box.top + box.fontSize <= code.top ||
        box.top >= caption.top + caption.fontSize, text);
    }
  }
});

test('各规格正反面核销码一致，核销或作废后不再显示核销码', () => {
  for (const volume of ['12.5 L', '15 L', '18.9 L']) {
    const { views } = sample('issued', volume);
    assert.equal(views.filter(v => v.text === volume.replace(' ', '')).length, 2);
    assert.equal(views.filter(v => v.text === 'TY00000001').length, 4);
    assert.deepEqual(views.filter(v => v.type === 'qrcode').map(v => v.text),
      ['t=SAMPLE-ONLY', 't=SAMPLE-ONLY']);
  }
  for (const status of ['void', 'redeemed']) {
    assert.ok(!sample(status).views.some(v => v.type === 'qrcode'));
  }
});
