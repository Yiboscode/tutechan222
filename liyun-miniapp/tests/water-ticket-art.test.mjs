import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import Jimp from 'jimp';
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
    assert.equal(side.some(v => v.text === '澧沄社区送水点 1'), back, '绑定门店仅在背面显示');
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

const src = '/pages/liyun-water/static/print/wechat-mini-code-white.png';

test('客户联省去商品小字，订水电话在票号下方、波浪纹上方', () => {
  const { views, css } = sample('issued');
  const label = views.find(v => v.text === '订水电话').css;
  const numbers = views.filter(v => v.text === '15207446688');
  assert.equal(numbers.length, 1);
  const phone = numbers[0].css;
  const face = views.find(v => v.text === '一票壹桶').css;
  const serial = views.find(v => v.text === 'TY00000001').css;
  const waves = views.find(v => v.src?.endsWith('/waves.png')).css;
  assert.ok(!views.some(v => v.text === '澧沄天然山泉水'));
  assert.ok(face.top + face.fontSize < serial.top);
  assert.ok(serial.top + serial.fontSize < Math.min(label.top, phone.top));
  assert.equal(label.top + label.fontSize, phone.top + phone.fontSize);
  assert.ok(label.left + label.width < phone.left);
  assert.ok(phone.left + phone.width < css.width * .7);
  const gap = waves.top - (phone.top + phone.fontSize);
  assert.ok(gap > 0 && gap < phone.fontSize);
});

test('小程序码中心保持原色，码点和角标为白色，空白处透明', async () => {
  const png = readFileSync(new URL('..' + src.replace('-white', ''), import.meta.url));
  // The Sketch asset is a generic demo. Pin the code from the branded WeChat export.
  assert.equal(createHash('sha256').update(png).digest('hex'),
    'c6556092c9348321a8474f758f505aec5c01103e6c916b3a9ce72d9fc722acd3');
  const { width, height, data } = (await Jimp.read(png)).bitmap;
  const ink = (await Jimp.read(readFileSync(new URL('..' + src, import.meta.url)))).bitmap;
  assert.deepEqual([ink.width, ink.height], [width, height]);
  for (let i = 0; i < width * height; i++) {
    const offset = i * 4;
    const x = i % width + .5 - width / 2;
    const y = Math.floor(i / width) + .5 - height / 2;
    if (Math.hypot(x, y) <= 142) {
      assert.equal(ink.data.readUInt32BE(offset), data.readUInt32BE(offset));
      continue;
    }
    const alpha = ink.data[offset + 3];
    if (alpha) assert.equal(ink.data.readUIntBE(offset, 3), 0xffffff);
    if (data[offset] >= 247) assert.ok(alpha <= 9, '背景不应遮挡水景');
    if (data[offset] < 10) assert.ok(alpha > 244, '白色码点与角标不可缺失');
  }
});

test('小程序码位置和原水景保持不变，不带白底、扫码提示或模拟说明', () => {
  for (const status of ['issued', 'redeemed', 'void']) {
    const { views, css } = sample(status);
    const codes = views.filter(v => v.type === 'image' && v.src === src);
    assert.equal(codes.length, 1);
    const code = codes[0].css;
    assert.deepEqual([code.left, code.top, code.width, code.height], [1456, 786, 288, 288]);
    const photo = views.findIndex(v => v.src?.endsWith('/source-stream.jpg'));
    assert.ok(photo > 0);
    assert.equal(views[photo + 1].css.background, 'rgba(7, 31, 43, 0.72)');
    assert.equal(views[photo + 2].src.endsWith('/waves.png'), true);
    assert.equal(code.mixBlendMode, undefined);
    assert.equal(code.background, undefined);
    assert.equal(code.backgroundColor, undefined);
    assert.equal(code.width, code.height);
    assert.equal(code.objectFit, 'contain');
    assert.ok(code.top > css.height / 2 && code.top < css.height * .6);
    assert.ok(code.left > css.width * .75 && code.left + code.width < css.width);
    assert.ok(views.some(v => v.text === '限绑定门店使用'));
    for (const { css: box, text } of views.filter(v => v.type === 'text')) {
      assert.doesNotMatch(text || '', /模拟|仅供本机|微信扫码|进入小程序/);
      assert.ok(box.left + box.width <= code.left || box.top + box.fontSize <= code.top ||
        box.top >= code.top + code.height, text);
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
