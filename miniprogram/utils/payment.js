/**
 * 付款方式（2026-11-27）：微信支付、支付宝、银行卡。
 *
 * 服务端 /bootstrap 的 capabilities.payment_methods 决定显示哪些方式：
 *   wechat   真实微信支付（App 内跳转微信小程序付款，见 utils/api.js pay）
 *   alipay   mode=gateway 走支付宝开放平台（默认沙箱网关）；mode=simulated 为本地模拟收银台
 *   bankcard 模拟绑卡与付款（验证码直接显示在页面上，不发短信、不扣款）
 * 所有付款都在收银台页 pages/pay/index 完成。
 */
const api = require('./api');

function caps() { const app = getApp(); return (app && app.globalData && app.globalData.capabilities) || {}; }
// 微信小程序内交易须使用微信支付：真实（非沙箱/模拟）的支付宝、银行卡只在多端 App 中显示。
function methods() {
  const list = Array.isArray(caps().payment_methods) ? caps().payment_methods.filter(m => m && m.id) : [];
  return api.isApp() ? list : list.filter(m => m.id === 'wechat' || m.sandbox === true);
}
function canPay() { const c = caps(); return c.online_payment === true || c.payments === true; }
function cashierUrl(orderId) { return '/pages/pay/index?id=' + encodeURIComponent(orderId); }
function path(orderId, suffix) { return '/orders/' + encodeURIComponent(orderId) + '/payment/' + suffix; }

module.exports = {
  methods, canPay, cashierUrl,
  alipayCreate: (orderId) => api.post(path(orderId, 'alipay'), {}),
  alipayConfirm: (orderId, tradeNo) => api.post(path(orderId, 'alipay/confirm'), { trade_no: tradeNo }),
  alipayRefresh: (orderId) => api.post(path(orderId, 'alipay/refresh'), {}),
  cards: () => api.get('/payment/bank-cards'),
  bindCard: (body) => api.post('/payment/bank-cards', body),
  verifyCard: (cardId, challengeId, code) => api.post('/payment/bank-cards/' + encodeURIComponent(cardId) + '/verify', { challenge_id: challengeId, code }),
  removeCard: (cardId) => api.del('/payment/bank-cards/' + encodeURIComponent(cardId)),
  cardPay: (orderId, cardId) => api.post(path(orderId, 'bankcard'), { card_id: cardId }),
  cardConfirm: (orderId, tradeNo, challengeId, code) => api.post(path(orderId, 'bankcard/confirm'), { trade_no: tradeNo, challenge_id: challengeId, code }),
};
