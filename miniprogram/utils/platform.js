/**
 * 运行环境判断（多端适配）。
 *
 * 同一套代码既打包成微信小程序，也可通过「小程序多端框架」打包成 Android / iOS App。
 * 官方文档：在多端 App 中 wx.getAppBaseInfo().host.env（或 wx.getSystemInfoSync().host.env）
 * 的值为 "SAAASDK"；在微信小程序中不是这个值。
 *
 * 这里用运行时判断，而不用条件编译注释（#if MP / #elif NATIVE）：
 * 条件编译需要在开发者工具勾选「启用条件编译」才生效，忘记勾选时所有分支都会被执行。
 */
function hostEnv() {
  try {
    if (typeof wx === 'undefined') return '';
    let info = null;
    if (typeof wx.getAppBaseInfo === 'function') info = wx.getAppBaseInfo();
    else if (typeof wx.getSystemInfoSync === 'function') info = wx.getSystemInfoSync();
    return (info && info.host && info.host.env) || '';
  } catch (e) {
    return '';
  }
}

/** true 表示运行在多端框架打包出来的 App 里（而不是微信小程序）。 */
function isApp() {
  return hostEnv() === 'SAAASDK';
}

module.exports = { isApp, hostEnv };
