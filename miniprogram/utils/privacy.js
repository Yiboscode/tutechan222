/**
 * 隐私授权（第 21 条修改）。
 *
 * 微信小程序：优先调用微信官方的 wx.requirePrivacyAuthorize（基础库 ≥ 2.32.3）。
 *   用户未同意时由微信弹出官方隐私弹窗，内容为「小程序后台 → 设置 → 服务内容声明 →
 *   用户隐私保护指引」中填写的指引。旧版基础库没有该接口时，退回到下面的自定义确认框。
 * 多端 App：App 启动时由原生「隐私政策提示框」征得同意（project.miniapp.json 中配置）。
 *   若开启了「浏览模式」，用户可能尚未同意，这里用 wx.miniapp.getPrivacySetting /
 *   agreePrivacyAuthorization 补征同意。
 */
const platform = require('./platform');
const AGREEMENT_KEY = 'mall_privacy_agreed';

function agreed() {
  try {
    return wx.getStorageSync(AGREEMENT_KEY) === '1';
  } catch (e) {
    return false;
  }
}

function agree() {
  try {
    wx.setStorageSync(AGREEMENT_KEY, '1');
  } catch (e) { /* storage unavailable: session-only consent still works */ }
}

function ask(content) {
  return new Promise((resolve) => wx.showModal({
    title: '隐私保护提示',
    content,
    confirmText: '同意并继续',
    cancelText: '暂不同意',
    success: (result) => resolve(!!result.confirm),
    fail: () => resolve(false),
  }));
}

function refused() {
  return new Error('需要同意《隐私保护指引》后才能使用该功能');
}

// 旧基础库兜底：自定义确认框 + 本地记录
function localConsent() {
  if (agreed()) return Promise.resolve(true);
  return ask('使用定位、拍照/相册、保存图片等功能前，请阅读并同意《隐私保护指引》（可在「我的 → 隐私保护指引」查看全文）。')
    .then((ok) => {
      if (!ok) throw refused();
      agree();
      return true;
    });
}

function appConsent() {
  const m = wx.miniapp;
  if (!m || typeof m.getPrivacySetting !== 'function' || typeof m.agreePrivacyAuthorization !== 'function') {
    return Promise.resolve(true); // 未开启浏览模式：启动弹窗已强制同意
  }
  return new Promise((resolve, reject) => m.getPrivacySetting({
    success: (res) => {
      if (!res || !res.needAuthorization) { resolve(true); return; }
      ask('该功能会使用你的个人信息（如位置、相册），需要先同意《隐私政策》。').then((ok) => {
        if (!ok) { reject(refused()); return; }
        m.agreePrivacyAuthorization({ success: () => resolve(true), fail: () => reject(refused()) });
      });
    },
    fail: () => resolve(true),
  }));
}

/** 在调用涉及隐私的接口前调用；拒绝时 reject。 */
function requirePrivacy() {
  if (platform.isApp()) return appConsent();
  if (typeof wx.requirePrivacyAuthorize === 'function') {
    return new Promise((resolve, reject) => wx.requirePrivacyAuthorize({
      success: () => { agree(); resolve(true); },
      fail: () => reject(refused()),
    }));
  }
  return localConsent();
}

/** 先征得隐私同意，再调用 wx 风格接口（success/fail）。 */
function withPrivacy(api, options) {
  return requirePrivacy().then(() => new Promise((resolve, reject) => {
    api({ ...options, success: resolve, fail: reject });
  }));
}

/** 打开微信官方的《小程序用户隐私保护指引》页面（仅微信小程序）。 */
function openContract() {
  return new Promise((resolve, reject) => {
    if (platform.isApp() || typeof wx.openPrivacyContract !== 'function') {
      reject(new Error('当前环境不支持打开官方隐私指引页面'));
      return;
    }
    wx.openPrivacyContract({ success: resolve, fail: (e) => reject(new Error((e && e.errMsg) || '隐私指引打开失败')) });
  });
}

module.exports = { agreed, agree, requirePrivacy, withPrivacy, openContract };
