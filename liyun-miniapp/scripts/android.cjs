// Build an independent Android project. Do not write app registrations into the
// shared mini-program manifest, and never copy local .env files or signing keys.
const fs = require('node:fs');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { Resvg } = require('@resvg/resvg-js');
const root = path.resolve(__dirname, '..');
const mode = process.argv[2];
if (!['app','release','preview','fixture'].includes(mode)) throw new Error('请选择 Android 构建类型');
const fixture = mode === 'fixture';
const release = mode === 'release' || fixture;
const env = { ...process.env };
if (fixture) Object.assign(env,{
  LIYUN_DCLOUD_APP_ID:'__UNI__0123456',
  SHOPRO_ANDROID_WX_APP_ID:'wx0000000000000002',
  SHOPRO_ANDROID_ALIPAY_APP_ID:'2026000000000001',
  SHOPRO_WORK_API:'https://merchant.example.invalid/mall-api',
});
const value = (key) => release ? String(env[key] || '').trim() : '';
const mobile = value('SHOPRO_ANDROID_WX_APP_ID');
const alipay = value('SHOPRO_ANDROID_ALIPAY_APP_ID');
const api = value('SHOPRO_WORK_API');
const dcloud = value('LIYUN_DCLOUD_APP_ID');
if (release) {
  if (!/^__UNI__[A-Za-z0-9]{7,32}$/.test(dcloud)) throw new Error('请配置新应用的 LIYUN_DCLOUD_APP_ID');
  if (!/^wx[A-Za-z0-9]{16}$/.test(mobile) || !/^\d{16}$/.test(alipay))
    throw new Error('请配置两套移动应用 AppID');
  if (!/^https:\/\/[a-z0-9.-]+\.[a-z]{2,}(:\d{1,5})?\/mall-api$/i.test(api))
    throw new Error('SHOPRO_WORK_API 必须指向正式 HTTPS 业务服务的 /mall-api');
  if (!fixture && /\.(invalid|example|test)$/i.test(new URL(api).hostname))
    throw new Error('正式 APK 不能连接测试占位域名');
}
env.SHOPRO_WORK_API = api;
env.SHOPRO_ANDROID_WX_APP_ID = mobile;
env.SHOPRO_ANDROID_ALIPAY_APP_ID = alipay;
const dist = path.join(root,'dist');
fs.mkdirSync(dist,{recursive:true});
const folder = path.join(dist, fixture ? 'android-fixture' : release ? 'android-release-project' : mode === 'preview' ? 'android-review' : 'android-app');
if (fs.existsSync(folder)) {
  if (fs.lstatSync(folder).isSymbolicLink() || !fs.existsSync(path.join(folder,'.generated-android')))
    throw new Error('构建目录不是上一次自动生成的目录，已停止覆盖');
  fs.rmSync(folder,{recursive:true});
}
fs.mkdirSync(folder);
fs.writeFileSync(path.join(folder,'.generated-android'),'Generated build output only. Never store a keystore here.\n');
const svg = fs.readFileSync(path.join(root,'static/ly-home/spring.svg'),'utf8');
for (const [density, size] of Object.entries({mdpi:48,hdpi:72,xhdpi:96,xxhdpi:144,xxxhdpi:192})) {
  const icon = svg.replace('viewBox="0 0 64 64"', 'viewBox="-14 -14 92 92"');
  const rendered = new Resvg(icon,{fitTo:{mode:'width',value:size},background:'#effaf6'}).render().asPng();
  const dest = mode === 'preview' ? path.join(folder,'res','mipmap-'+density,'ic_launcher.png')
    : path.join(folder,'unpackage/res/icons',size+'x'+size+'.png');
  fs.mkdirSync(path.dirname(dest),{recursive:true});
  fs.writeFileSync(dest,rendered);
}
const run = (exe,args,cwd) => execFileSync(exe,args,{cwd,env,stdio:'inherit',windowsHide:true});
if (mode === 'preview') {
  // Build a fresh offline H5 tree so it cannot inherit a previous release URL.
  // The embedded site simulates Android wallets. Never enable this flag for the public H5 build.
  env.UNI_CUSTOM_CONTEXT = JSON.stringify({ LIYUN_ANDROID_REVIEW: true });
  env.UNI_INPUT_DIR = root;
  env.UNI_OUTPUT_DIR = path.join(folder,'assets/site');
  run(process.execPath,[require.resolve('@dcloudio/vite-plugin-uni/bin/uni.js'),'build','-p','h5'],root);
  const html = path.join(env.UNI_OUTPUT_DIR,'index.html');
  const entry = fs.readFileSync(html,'utf8');
  if (!entry.includes('<head>')) throw new Error('缺少应用入口');
  fs.writeFileSync(html,entry.replace('<head>','<head><script>window.__LIYUN_OFFLINE_PREVIEW__=true;window.__LIYUN_ANDROID_REVIEW__=true;</script>'));
  run(process.platform === 'win32' ? 'python' : 'python3',[path.join(root,'android-preview/build.py')],root);
} else {
  const copy = ['package.json','package-lock.json','App.vue','main.js','index.html','pages.json',
    'uni.scss','vite.config.js','mock','pages','sheep','static','uni_modules','utils','androidPrivacy.json','LICENSE','scripts','android-preview'];
  for (const name of copy) fs.cpSync(path.join(root,name),path.join(folder,name),{recursive:true});
  const manifest = JSON.parse(fs.readFileSync(path.join(root,'manifest.json'),'utf8'));
  manifest.appid = dcloud;
  manifest.description = release ? '澧沄臻品商城和社区订水' : '澧沄臻品本地体验';
  manifest.versionName = '1.0.0';
  manifest.versionCode = '1';
  const app = manifest['app-plus'];
  const sdk = app.distribute.sdkConfigs;
  // OAuth and Share are separate products, outside the scope of the Android checkout.
  delete app.modules.Share;
  delete app.modules.OAuth;
  delete sdk.share;
  delete sdk.oauth;
  if (release) {
    sdk.payment.weixin.appid = mobile;
    sdk.payment.weixin.__platform__ = ['android'];
    sdk.payment.alipay.__platform__ = ['android'];
  } else {
    delete app.modules.Payment;
    delete sdk.payment;
  }
  fs.writeFileSync(path.join(folder,'manifest.json'),JSON.stringify(manifest,null,2)+'\n');
  if (release) fs.writeFileSync(path.join(folder,'.env.production'),[
    'SHOPRO_WORK_API='+api,'SHOPRO_ANDROID_WX_APP_ID='+mobile,'SHOPRO_ANDROID_ALIPAY_APP_ID='+alipay,''
  ].join('\n'));
  env.UNI_INPUT_DIR = folder;
  env.UNI_OUTPUT_DIR = path.join(folder,'unpackage/dist/build/app-plus');
  run(process.execPath,[require.resolve('@dcloudio/vite-plugin-uni/bin/uni.js'),'build','-p','app'],folder);
  const built = JSON.parse(fs.readFileSync(path.join(env.UNI_OUTPUT_DIR,'manifest.json'),'utf8'));
  if (built.id !== dcloud || (!!built.permissions?.Payment) !== release) throw new Error('打包身份或支付模块不匹配');
  if (release) {
    const code = fs.readFileSync(path.join(env.UNI_OUTPUT_DIR,'app-service.js'),'utf8');
    if (![api,mobile,alipay].every(s=>code.includes(s))) throw new Error('移动支付配置未进入 Android 构建');
  }
  console.log('Android 工程已编译',folder);
  if (fixture || !release) run(process.execPath,[path.join(root,'scripts/android-smoke.cjs'),folder],root);
}
