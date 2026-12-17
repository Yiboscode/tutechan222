const config = require('../config');
const platform = require('./platform');
const privacy = require('./privacy');
const sessionKey = 'mall_session_token';
function origin() {
  const value = String(config.apiOrigin || '').replace(/\/+$/, '');
  if (!/^https:\/\//.test(value)) throw new Error('尚未配置商城 HTTPS API 域名，请按 miniprogram/README.md 完成部署配置。');
  return value;
}
function token() { return wx.getStorageSync(sessionKey) || ''; }
function clearSession() { wx.removeStorageSync(sessionKey); }
function saveSession(data) {
  if (!data.token) throw new Error('服务端未返回小程序会话 token，登录未完成');
  wx.setStorageSync(sessionKey, data.token);
  getApp().globalData.user = data.user;
}
function absolute(url) { return !url || /^https?:/.test(url) ? url : origin() + url; }
function query(params) { return Object.entries(params).filter(([,v]) => v !== '' && v != null).map(([k,v]) => encodeURIComponent(k) + '=' + encodeURIComponent(v)).join('&'); }
function request(method, path, data) {
  return new Promise((resolve, reject) => {
    let base; try { base = origin(); } catch (e) { reject(e); return; }
    wx.request({ url: base + '/mall-api' + path, method, data, timeout: 30000,
      header: { 'Content-Type': 'application/json', ...(token() ? { Authorization: 'Bearer ' + token() } : {}) },
      success(response) {
        const payload = response.data || {};
        if (response.statusCode >= 200 && response.statusCode < 300) { resolve(payload.data === undefined ? payload : payload.data); return; }
        if (response.statusCode === 401) { clearSession(); getApp().globalData.user = null; }
        const detail = payload.error || payload.detail || {};
        const error = new Error(detail.message || '请求未完成（' + response.statusCode + '）'); error.status = response.statusCode; error.code = detail.code; reject(error);
      }, fail(error) { reject(new Error(error.errMsg || '无法连接商城服务')); },
    });
  });
}
function upload(filePath, kind) {
  return new Promise((resolve,reject) => {
    let base;try { base=origin(); } catch(e) { reject(e);return; }
    wx.uploadFile({url:base+'/mall-api/media',filePath,name:'file',formData:{kind:kind||'image'},header:{Authorization:'Bearer '+token()},
      success(response) { let payload;try{payload=JSON.parse(response.data);}catch{reject(new Error('上传响应无法读取'));return;}
        if(response.statusCode===401){clearSession();getApp().globalData.user=null;}
        if(response.statusCode>=200&&response.statusCode<300)resolve(payload.data);else reject(new Error(payload.error && payload.error.message || '上传失败'));},fail(e){reject(new Error(e.errMsg||'上传失败'));}});
  });
}
function loginCode() {
  // 多端 App 中 wx.login 只能用于开发调试，不能作为正式方案（见多端文档「wx.login 说明」），App 内不做微信关联。
  if (platform.isApp()) return Promise.reject(new Error('App 内不支持关联微信；需要微信付款时会跳转到微信小程序完成'));
  return new Promise((resolve,reject) => wx.login({success:r=>r.code?resolve(r.code):reject(new Error('微信未返回登录 code')),fail:e=>reject(new Error(e.errMsg||'微信登录失败'))}));
}
function chooseImages(count) {
  return privacy.requirePrivacy().then(()=>new Promise((resolve,reject)=>{
    const options={count:Math.max(1,Math.min(9,Number(count)||1)),sourceType:['album','camera'],
      success:r=>resolve({tempFiles:r.tempFiles||((r.tempFilePaths||[]).map(tempFilePath=>({tempFilePath})))}),
      fail:e=>reject(new Error(e.errMsg&&e.errMsg.includes('cancel')?'已取消选择图片':e.errMsg||'未能选择图片'))};
    if(typeof wx.chooseMedia==='function')wx.chooseMedia({...options,mediaType:['image']});
    else if(typeof wx.chooseImage==='function')wx.chooseImage(options);
    else reject(new Error('当前微信版本不支持选图，请升级微信后重试'));
  }));
}
// 第 26 条：关联微信改为可选。是否已在本机为当前账号关联过，记在本地（服务端没有查询接口，服务端地址不改）。
function linkedKey() { const app = getApp(); const user = app && app.globalData && app.globalData.user; return user && user.id ? 'mall_wechat_linked:' + user.id : ''; }
function wechatLinked() { const key = linkedKey(); try { return !!key && wx.getStorageSync(key) === '1'; } catch (e) { return false; } }
function markWechatLinked() { const key = linkedKey(); if (key) { try { wx.setStorageSync(key, '1'); } catch (e) { /* 仅影响下次是否再询问 */ } } }
async function linkWechat() { const result = await request('POST','/auth/wechat/link',{code:await loginCode()}); markWechatLinked(); return result; }
// 微信一键登录：已绑定的账号直接登录；新微信返回 need_register 和注册凭证（10 分钟有效）。
async function wechatLogin() { return request('POST','/auth/wechat/login',{code:await loginCode()}); }
function wechatRegister(body) { return request('POST','/auth/wechat/register',body); }
function askLinkForPayment() {
  return new Promise(resolve => wx.showModal({ title: '关联微信后付款', content: '微信支付需要把当前微信与你的商城账号关联（只用于识别付款人，不获取头像和昵称）。是否同意并继续付款？', confirmText: '同意并付款', cancelText: '暂不付款', success: r => resolve(!!r.confirm), fail: () => resolve(false) }));
}
// 多端 App：服务端没有 App 支付下单接口（服务端不改），因此跳转到微信小程序的订单页完成付款。
// 需要：config.js 填写 miniProgramUserName（小程序原始 ID，gh_ 开头）、project.miniapp.json 勾选 Open SDK、
// 多端应用已绑定微信开放平台移动应用。
function payInMiniProgram(orderId) {
  const userName = String(config.miniProgramUserName || '').trim();
  if (!/^gh_[0-9A-Za-z]+$/.test(userName)) return Promise.reject(new Error('App 内付款需在 config.js 填写小程序原始 ID（gh_ 开头）'));
  const m = wx.miniapp;
  if (!m || typeof m.launchMiniProgram !== 'function') return Promise.reject(new Error('当前 App 未启用微信开放能力（Open SDK），无法跳转到小程序付款'));
  return new Promise((resolve, reject) => m.launchMiniProgram({
    userName, path: 'pages/orders/index?id=' + encodeURIComponent(orderId), miniprogramType: 0,
    success: () => resolve({ id: orderId, status: 'pending_payment', launched: true }),
    fail: e => reject(new Error((e && e.errMsg) || '未能打开微信小程序，请确认手机已安装微信')),
  }));
}
async function pay(orderId) {
  const capabilities = getApp().globalData.capabilities || {};
  if (capabilities.payments !== true) throw new Error('当前环境未开启微信支付');
  if (platform.isApp()) return payInMiniProgram(orderId);
  // 第 26 条：首次在本机付款前先征得同意再关联（付款接口会用 wx_code 关联当前微信）。
  if (!wechatLinked() && !(await askLinkForPayment())) throw new Error('已暂停付款，当前微信未关联。可在订单中继续付款');
  const result = await request('POST','/orders/'+encodeURIComponent(orderId)+'/payment',{mode:'jsapi',wx_code:await loginCode()});
  markWechatLinked();
  const params=result.payment_params;
  if(!params)throw new Error('支付服务未返回微信支付参数，订单仍以服务端状态为准');
  await new Promise((resolve,reject)=>wx.requestPayment({timeStamp:String(params.timeStamp),nonceStr:params.nonceStr,package:params.package,signType:params.signType||'RSA',paySign:params.paySign,success:resolve,fail:e=>reject(new Error(e.errMsg&&e.errMsg.includes('cancel')?'已取消微信付款，可在订单中继续支付':e.errMsg||'微信付款未完成'))}));
  // 由支付签名回调或服务端主动查询确认付款，不在客户端改订单状态。
  return request('POST','/orders/'+encodeURIComponent(orderId)+'/payment/refresh',{});
}
async function sandboxPay(orderId) {
  const capabilities = getApp().globalData.capabilities || {};
  if (capabilities.sandbox !== true) throw new Error('当前环境不允许模拟付款');
  const accepted = await new Promise(resolve => wx.showModal({title:'模拟付款（测试）',content:'仅验证订单流程，不会扣款或产生真实资金到账。是否继续？',success:r=>resolve(!!r.confirm),fail:()=>resolve(false)}));
  if (!accepted) throw new Error('已取消模拟付款');
  return request('POST','/orders/'+encodeURIComponent(orderId)+'/sandbox-pay',{});
}
function key(prefix) { return (prefix||'mp')+'-'+Date.now()+'-'+Math.random().toString(36).slice(2,12); }
async function withdraw(amountCents) {
  if (!Number.isSafeInteger(amountCents) || amountCents <= 0) throw new Error('提现金额必须为正数');
  const user = getApp().globalData.user;
  if (!user || !token()) throw new Error('请先登录商城账号');
  const storageKey = 'mall_pending_withdrawal:' + user.id + ':' + amountCents;
  const requestKey = wx.getStorageSync(storageKey) || key('withdraw');
  wx.setStorageSync(storageKey, requestKey);
  const result = await request('POST', '/finance/withdrawals', { amount_cents: amountCents, idempotency_key: requestKey });
  wx.removeStorageSync(storageKey);
  return result;
}
module.exports={wechatLinked,markWechatLinked,wechatLogin,wechatRegister,isApp:platform.isApp,get:(path)=>request('GET',path),post:(path,body)=>request('POST',path,body||{}),patch:(path,body)=>request('PATCH',path,body),del:(path)=>request('DELETE',path),request,upload,chooseImages,pay,sandboxPay,linkWechat,withdraw,absolute,query,token,clearSession,saveSession,key};
