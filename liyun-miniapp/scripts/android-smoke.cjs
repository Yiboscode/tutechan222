// Execute the compiled App logic with an Android-shaped uni interface and no DOM.
// This exercises registration and initial rendering only, not a native wallet or device.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const Vue = require('vue');
const { renderToString } = require('vue/server-renderer');
const project = process.argv[2];
const root = path.join(project, 'unpackage/dist/build/app-plus');
const routes = JSON.parse(fs.readFileSync(path.join(project, 'pages.json'), 'utf8'));
const expected = routes.pages.map(page => page.path);
for (const group of routes.subPackages || [])
  for (const entry of group.pages) expected.push(group.root + '/' + entry.path);
const registry = new Map(), memory = new Map();
const info = {
  statusBarHeight: 24, platform: 'android', uniPlatform: 'app', windowWidth: 390, windowHeight: 844,
  screenHeight: 890, safeArea: { bottom: 844 }, safeAreaInsets: { top: 24, bottom: 0 }, pixelRatio: 3,
  language: 'zh-Hans', system: 'Android 14',
};
const uni = {
  getSystemInfoSync: () => info, getWindowInfo: () => info, getDeviceInfo: () => info,
  getAppBaseInfo: () => info, getLocale: () => info.language,
  getStorageSync: key => memory.get(key), setStorageSync: (key, value) => memory.set(key, value),
  setStorage: ({ key, data }) => memory.set(key, data), removeStorageSync: key => memory.delete(key),
  getStorageInfoSync: () => ({ keys: [...memory.keys()] }),
  $on() {}, $off() {}, $emit() {}, upx2px: n => n * 390 / 750,
};
let app;
const createVueApp = entry => {
  app = Vue.createSSRApp(entry);
  app.mount = () => {};
  return app;
};
const errors = [];
const context = {
  uni, Vue: { ...Vue, createVueApp, injectHook() {} }, setTimeout, clearTimeout, setInterval, clearInterval,
  console: { log() {}, warn() {}, error: msg => errors.push(String(msg).slice(0, 100)) },
  plus: { os: { name: 'Android' }, runtime: { appid: '__UNI__0123456' }, screen: { resolutionWidth: 390, resolutionHeight: 844 } },
  getApp: () => ({ globalData: {} }), getCurrentPages: () => [], __uniConfig: { styles: {} },
  __definePage: (name, view) => registry.set(name, view),
};
async function run() {
  const service = fs.readFileSync(path.join(root, 'app-service.js'), 'utf8');
  vm.runInNewContext('delete Array.prototype.at;\n' + service, context,
    { filename: 'app-service.js', timeout: 5000 });
  assert.deepEqual([...registry.keys()].sort(), expected.sort());
  for (const [name, component] of registry) {
    const child = Vue.createSSRApp(component);
    child.config.warnHandler = message => {
      if (!message.includes('resolve component')) errors.push(name + ' ' + message.slice(0, 100));
    };
    Object.assign(child._context.provides, app._context.provides);
    const html = await renderToString(child);
    assert.ok(html.length, name);
    if (name === 'pages/liyun-shop/home') assert.match(html, /澧沄臻品/);
  }
  assert.deepEqual(errors, []);
  console.log('Android 页面注册与无浏览器环境初始渲染通过', registry.size);
}
run().then(() => process.exit(0), error => {
  console.error(error.message.slice(0, 650));
  process.exit(1);
});
