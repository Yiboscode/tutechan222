import { confirm, request, path, preview, configured } from './work.js';
import { money } from './model.js';
import { pendingPayment } from './shopping.js';
import { supportsWallet } from '../../utils/payment-wallets.js';
// #ifdef H5
import { alipayForm, wechatH5Url } from './shopping.js';
// #endif
// #ifdef APP-PLUS
import { appPayment, installedPayments, openAppPayment } from './app-pay.js';
// #endif

// Store one key per endpoint, account and order. A second tab cannot overwrite another checkout.
const prefix = (buyer) => 'liyun.checkout.pending.v2:' +
  encodeURIComponent(configured || 'same-origin') + ':' + encodeURIComponent(buyer) + ':';
const pendingKey = (buyer, id) => prefix(buyer) + encodeURIComponent(id);

export function resumePayment(buyer, id) {
  if (preview() || !buyer) return null;
  const now = Date.now();
  const keys = id ? [pendingKey(buyer, id)] :
    uni.getStorageInfoSync().keys.filter((key) => key.startsWith(prefix(buyer)));
  let latest = null;
  for (const key of keys) {
    const row = uni.getStorageSync(key);
    if (row?.method && !supportsWallet(row.method)) continue;
    const pending = pendingPayment(row, buyer, now);
    if (!pending || key !== pendingKey(buyer, pending.id)) {
      if (row) uni.removeStorageSync(key);
      continue;
    }
    if (!latest || pending.at >= latest.at) latest = pending;
  }
  return latest;
}

export function clearPayment(id, buyer) {
  if (id && buyer) uni.removeStorageSync(pendingKey(buyer, id));
}

function remember(order, method, channel) {
  uni.setStorageSync(pendingKey(order.user_id, order.id),
    { id: order.id, buyer: order.user_id, method, at: Date.now(),
      ...(channel === 'app' ? { total_cents: order.total_cents } : {}) });
}

function checkPaymentContext(id, method, order) {
  const pending = resumePayment(order.user_id, id);
  if (order.id !== id || !order.user_id || (order.payment_provider != null && order.payment_provider !== method) ||
      (pending && pending.method !== method) ||
      (pending?.total_cents != null && order.total_cents != null && pending.total_cents !== order.total_cents))
    throw new Error('支付渠道或订单已变更，请重新核对');
  return order.total_cents ?? pending?.total_cents;
}

export async function refreshPayment(id, method, expected) {
  if (!supportsWallet(method) || preview()) throw new Error('请进入原支付渠道查询');
  const amount = expected && checkPaymentContext(id, method, expected);
  let endpoint = '/payment/refresh';
  // #ifndef MP-WEIXIN
  if (method === 'alipay') endpoint = '/payment/alipay/refresh';
  // #endif
  const result = await request('/orders/' + path(id) + endpoint, {});
  // The provider is absent on an unpaid order. Once money is recorded it must match the attempted wallet.
  if (expected && (result?.id !== id || result.user_id !== expected.user_id || !result.status ||
      !Number.isSafeInteger(result.total_cents) || result.total_cents <= 0 ||
      (amount != null && result.total_cents !== amount) ||
      ((result.payment_provider != null || result.paid_at || result.status === 'paid') && result.payment_provider !== method)))
    throw new Error('付款结果与订单不一致，请再次查询');
  return result;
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

export async function payOrder(order, method, current = () => true) {
  if (preview() || !order?.user_id || !order.id || order.status !== 'pending_payment' ||
      !Number.isSafeInteger(order.total_cents) || order.total_cents <= 0)
    throw new Error('请先刷新并确认待付款订单');
  if (!supportsWallet(method?.id) && !(method?.id === 'test' && method.simulated))
    throw new Error('当前客户端暂不支持该支付方式');
  const base = '/orders/' + path(order.id);
  const hint = method.simulated || method.sandbox
    ? '仅用于测试订单流程，不会扣款。'
    : method.channel === 'jsapi'
    ? '将使用当前微信身份付款，未关联时将与本账号关联。'
    : '请核实收款商家和金额。发起后请使用同一支付方式继续。';
  if (!(await confirm(method.name, '应付 ' + money(order.total_cents) + '。' + hint, '继续'))) return;
  // #ifdef APP-PLUS
  if (method.channel === 'app') {
    const assertCurrent = () => {
      if (preview() || !current()) throw new Error('账户或订单已切换，请重新核对');
    };
    if (!(await installedPayments([method])).length)
      throw new Error('当前设备无法使用所选支付方式，请检查应用安装及配置');
    assertCurrent();
    checkPaymentContext(order.id, method.id, order);
    const result = method.id === 'wechat'
      ? await request(base + '/payment', { mode: 'app' })
      : await request(base + '/payment/alipay', { channel: 'app' });
    assertCurrent();
    const payment = appPayment(result, order, method.id);
    remember(order, method.id, method.channel);
    await openAppPayment(payment);
    assertCurrent();
    const verified = await refreshPayment(order.id, method.id, order);
    assertCurrent();
    return verified;
  }
  // #endif
  if (method.id === 'test' && method.simulated) return request(base + '/sandbox-pay', {});
  // #ifndef MP-WEIXIN
  if (method.id === 'alipay' && method.simulated) {
    const trade = await request(base + '/payment/alipay', {});
    if (trade.mode !== 'simulated' || trade.amount_cents !== order.total_cents)
      throw new Error('支付信息已变更，请重新核对');
    return request(base + '/payment/alipay/confirm', { trade_no: trade.trade_no });
  }
  // #endif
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
