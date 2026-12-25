import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';
import assets from '../scripts/wechat-assets.cjs';
import { sampleRequest } from '../pages/liyun-work/sample-store.js';

const origin = 'https://liyunzp.ltd';
const local = 'https://127.0.0.1:18901';
const source = fileURLToPath(new URL('..', import.meta.url));
const movie = 'static/liyun/water-source.mp4';
const printCode = 'pages/liyun-water/static/print/wechat-mini-code-white.png';

test('Only published app media use HTTPS, with no double prefix, tab, API or credential rewrites', () => {
  for (const item of [movie, 'pages/liyun-shop/flow/static/photo.jpg',
    'pages/liyun-water/static/paper-ticket/waves.png', 'pages/liyun-account/extra/static/icon.png']) {
    const next = assets.remoteText('"/' + item + '"', origin);
    assert.equal(next, '"' + origin + '/' + item + '"');
    assert.equal(assets.remoteText(next, origin), next);
  }
  const untouched = '"/static/ly-home/dragon.png" "/static/liyun/figma/member-wave.jpg" "/static/liyun/tabs/tab-water.png" "/mall-api/media/m_x" "/private/photo.jpg" "/pages/liyun-work/static/test.svg"';
  assert.equal(assets.remoteText(untouched, origin), untouched);
  assert.equal(assets.remoteText('"/' + printCode + '"', origin), '"/' + printCode + '"');
  assert.equal(assets.remoteText('url(/static/liyun/image.png)', origin), 'url(' + origin + '/static/liyun/image.png)');
  assert.throws(() => assets.remoteText(untouched, 'http://liyunzp.ltd'));
  assert.throws(() => assets.remoteText(untouched, origin + '.example'));
  assert.throws(() => assets.remoteText(untouched, 'https://127.0.0.1:18901/private'));
});

function project(t) {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'liyun-mp-check-'));
  t.after(() => fs.rmSync(tmp, { recursive:true, force:true }));
  const build = path.join(tmp, 'mp-weixin');
  fs.mkdirSync(path.join(build, 'static/liyun/tabs'), { recursive: true });
  fs.writeFileSync(path.join(build, 'app.json'), '{}');
  fs.writeFileSync(path.join(build, 'project.config.json'), JSON.stringify({ appid:'touristappid', setting:{ urlCheck:false } }));
  fs.writeFileSync(path.join(build, 'app.js'), 'const movie="/' + movie + '"');
  fs.copyFileSync(path.join(source, movie), path.join(build, movie));
  return build;
}

test('Loopback packaging removes only byte-verified public copies and leaves source and offline icons intact', t => {
  const build = project(t);
  const icon = path.join(build,'static/liyun/tabs/tab-water.png');
  fs.mkdirSync(path.dirname(path.join(build, printCode)), { recursive: true });
  fs.copyFileSync(path.join(source, printCode), path.join(build, printCode));
  fs.writeFileSync(icon, 'local-icon');
  const digest = createHash('sha256').update(fs.readFileSync(path.join(source, movie))).digest('hex');
  assets.finish(build,local);
  assert.equal(fs.existsSync(path.join(build,movie)), false);
  assert.equal(fs.readFileSync(icon, 'utf8'), 'local-icon');
  assert.deepEqual(fs.readFileSync(path.join(build, printCode)), fs.readFileSync(path.join(source, printCode)));
  const manifest = JSON.parse(fs.readFileSync(path.join(build, '../mp-media.json')));
  assert.equal(manifest.files[0].sha256,digest);
  assert.equal(manifest.files[0].path,movie);
  assert.equal(manifest.origin,local);
  assert.equal(createHash('sha256').update(fs.readFileSync(path.join(source,movie))).digest('hex'),digest);
  assert.throws(()=>assets.finish(build,local));
});

test('Do not modify a mismatched media file, a bound test project, or a non-build directory', t => {
  const build = project(t);
  assert.throws(() => assets.finish(build), /Unexpected/);
  fs.writeFileSync(path.join(build,movie),'unverified');
  assert.throws(() => assets.finish(build,local), /does not match/);
  assert.equal(fs.readFileSync(path.join(build,movie),'utf8'),'unverified');
  assert.ok(!fs.readFileSync(path.join(build,'app.js'),'utf8').includes(local));
  fs.writeFileSync(path.join(build,'project.config.json'), '{"appid":"bound","setting":{"urlCheck":true}}');
  assert.throws(()=>assets.finish(build,local), /tourist/);
});

test('Offline order progress stays simulated and is checked for each buyer', t => {
  const before = globalThis.uni;
  t.after(() => { if (before) globalThis.uni=before; else delete globalThis.uni; });
  const records = new Map();
  globalThis.uni = {getStorageSync: k=>records.get(k),setStorageSync:(k,v)=>records.set(k,v)};
  const buyer = {id:'employee'};
  const lookup = '/orders/o2/tracking';
  const response = sampleRequest(buyer,lookup,undefined,'GET');
  assert.equal(response.simulated,true);
  assert.ok(response.events.some(e=>e.note.includes('发货')));
  assert.throws(()=>sampleRequest({id:'other'},lookup,undefined,'GET'));
  assert.equal(sampleRequest(buyer,lookup,undefined,'GET').events.length,response.events.length);
});
