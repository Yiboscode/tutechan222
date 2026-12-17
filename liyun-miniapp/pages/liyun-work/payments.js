import { confirm, request, path, preview } from './work.js';
import { money } from './model.js';
import { alipayForm, pendingPayment, wechatH5Url } from './shopping.js';

const pendingKey = 'liyun.checkout.pending.v1';

export function resumePayment(buyer) {
  if (preview()) return null;
  const row = uni.getStorageSync(pendingKey);
  const pending = pendingPayment(row, buyer, Date.now());
  if (row && !pending) uni.removeStorageSync(pendingKey);
  return pending;
}

export function clearPayment(id) {
  if (uni.getStorageSync(pendingKey)?.id === id) uni.removeStorageSync(pendingKey);
}

function remember(order, method) {
  // The browser return URL is never evidence of payment. Only the authenticated query may confirm it.
  uni.setStorageSync(pendingKey, { id: order.id, buyer: order.user_id, method, at: Date.now() });
}

export function refreshPayment(id, method) {
  if (!['alipay', 'wechat'].includes(method) || preview()) throw new Error('请进入业务订单查询');
  return request('/orders/' + path(id) + '/payment/' + (method === 'alipay' ? 'alipay/' : '') + 'refresh', {});
}

// #ifdef H5
function submitAlipay(payment) {
  const form = document.createElement('form');
  form.method = 'POST';
  form.action = payment.action;
  form.acceptCharset = 'UTF-8';
  form.style.display = 'none';
  for (const [name, value] of Object.entries(payment.fields)) {
    const input = document.createElement('input');
    input.type = 'hidden';
    input.name = name;
    input.value = value;
    form.appendChild(input);
  }
  document.body.appendChild(form);
  try { form.submit(); } finally { form.remove(); }
}
// #endif

function checkWechat(response, order, channel) {
  if (response?.order_id !== order.id || response?.mode !== channel || response?.provider !== 'wechatpay')
    throw new Error('微信收银信息与当前订单不一致，请刷新订单');
}

export async function payOrder(order, method) {
  if (preview() || !order?.user_id || !order.id || order.status !== 'pending_payment' ||
      !Number.isSafeInteger(order.total_cents) || order.total_cents <= 0)
    throw new Error('请先刷新并确认待付款订单');
  const base = '/orders/' + path(order.id);
  const hint = method.simulated || method.sandbox
    ? '仅用于测试订单流程，不会扣款。'
    : method.channel === 'jsapi'
    ? '将使用当前微信身份付款，未关联时将与本账号关联。'
    : '请核实收款商家和金额。发起后请使用同一支付方式继续。';
  if (!(await confirm(method.name, '应付 ' + money(order.total_cents) + '。' + hint, '继续'))) return;
  if (method.id === 'test' && method.simulated) return request(base + '/sandbox-pay', {});
  if (method.id === 'alipay' && method.simulated) {
    const trade = await request(base + '/payment/alipay', {});
    if (trade.mode !== 'simulated' || trade.amount_cents !== order.total_cents)
      throw new Error('支付信息已变更，请重新核对');
    return request(base + '/payment/alipay/confirm', { trade_no: trade.trade_no });
  }
  // #ifdef H5
  if (method.id === 'alipay' && ['page', 'wap'].includes(method.channel)) {
    const trade = await request(base + '/payment/alipay', { channel: method.channel });
    const form = alipayForm(trade, order, method.channel, method.sandbox);
    remember(order, 'alipay');
    submitAlipay(form);
    return { redirected: true };
  }
  if (method.id === 'wechat' && ['h5', 'native'].includes(method.channel)) {
    const response = await request(base + '/payment', { mode: method.channel });
    checkWechat(response, order, method.channel);
    if (method.channel === 'native') {
      if (!/^data:image\/png;base64,[a-zA-Z0-9+/=]+$/.test(response.qr_data_url))
        throw new Error('未获取到微信付款码，请刷新重试');
      remember(order, 'wechat');
      return { qr: response.qr_data_url };
    }
    const url = wechatH5Url(response.h5_url, window.location.origin);
    remember(order, 'wechat');
    window.location.assign(url);
    return { redirected: true };
  }
  // #endif
  // #ifdef MP-WEIXIN
  if (method.id === 'wechat' && method.channel === 'jsapi') {
    const code = await new Promise((resolve, reject) =>
      uni.login({
        provider: 'weixin',
        success: (r) => resolve(r.code),
        fail: () => reject(new Error('未取得微信授权')),
      }),
    );
    if (!code) throw new Error('微信登录暂不可用');
    const res = await request(base + '/payment', { mode: 'jsapi', wx_code: code });
    checkWechat(res, order, 'jsapi');
    const params = res.payment_params;
    if (!params?.paySign || !params.nonceStr || !params.timeStamp ||
        !params.package?.startsWith('prepay_id=') || params.signType !== 'RSA')
      throw new Error('暂未获得有效支付信息，请核对订单状态');
    remember(order, 'wechat');
    // Both native callbacks can arrive before the provider notification. Always query the server.
    await new Promise((resolve) =>
      uni.requestPayment({
        provider: 'wxpay', timeStamp: String(params.timeStamp), nonceStr: params.nonceStr,
        package: params.package, signType: params.signType, paySign: params.paySign,
        success: resolve,
        fail: resolve,
      }),
    );
    return refreshPayment(order.id, 'wechat');
  }
  // #endif
  throw new Error('当前客户端暂不支持该支付方式');
}
