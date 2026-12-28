import { supportsWallet } from '../../utils/payment-wallets.js';

export const shoppingTabs = {
  water: '订水',
  goods: '特产',
  ticket: '水票',
  cart: '购物车',
  orders: '订单',
};
export const checkoutPath = { water: '/water/orders', goods: '/orders', ticket: '/water/tickets' };
export const orderLabels = {
  pending_payment: '待付款',
  paid: '待发货',
  shipped: '已发货',
  delivering: '配送中',
  delivered: '待确认收货',
  completed: '已完成',
  cancelled: '已取消',
  refund_pending: '售后处理中',
  refunded: '已退款',
};
export function stateText(order) {
  if (order.kind === 'ticket' && order.status === 'paid') return '待核销';
  if (order.status === 'shipped' && order.carrier_code === 'community') return '等待接单';
  return orderLabels[order.status] || order.status;
}
export const canReceive = (o) =>
  o.status === 'delivered' ||
  (o.status === 'shipped' && ['goods', 'water', 'gift'].includes(o.kind) &&
    !!o.carrier_code?.trim() && o.carrier_code !== 'community' && !!o.tracking_no?.trim());

export function nextQuantity(current, delta, stock, ticket = false) {
  const max = Math.min(stock, ticket ? 1000 : 10000);
  if (max < 1) return 0;
  return Math.max(1, Math.min(max, current + delta));
}

export function purchaseBody(kind, items, address, key, fromCart = false) {
  if (!address) throw new Error('请先选择收货地址');
  if (!Array.isArray(items) || !items.length || items.length > 100)
    throw new Error('请选择 1 至 100 种商品');
  const lines = items.map((item) => {
    const quantity = Number(item.quantity);
    if (
      !Number.isInteger(quantity) ||
      quantity < 1 ||
      quantity > (kind === 'ticket' ? 1000 : 10000)
    )
      throw new Error('请核对购买数量');
    if (quantity > item.stock) throw new Error('购买数量超过库存');
    return { product_id: item.product_id || item.id, quantity };
  });
  const base = { address_id: address, idempotency_key: key };
  if (kind === 'goods') return { ...base, items: lines, ...(fromCart ? { from_cart: true } : {}) };
  if (!['water', 'ticket'].includes(kind) || lines.length !== 1)
    throw new Error('订水或购买水票时请选择一种产品');
  return { ...base, ...lines[0] };
}

export function browserKind(agent) {
  if (/MicroMessenger/i.test(agent)) return 'wechat-browser';
  // #ifdef H5
  if (/AlipayClient/i.test(agent)) return 'alipay-browser';
  // #endif
  return /Android|iPhone|iPad|iPod|Mobile/i.test(agent) ? 'mobile' : 'desktop';
}

export function allowedPayments(capabilities, client) {
  const methods = [];
  const app = client === 'app';
  if (app && capabilities?.sandbox) return [];
  const list = Array.isArray(capabilities?.payment_methods) ? capabilities.payment_methods : [];
  // #ifndef H5
  const wechat = list.find((m) => m?.id === 'wechat' && m.mode === 'real');
  const wx = { 'mp-weixin': 'jsapi', app: 'app' }[client];
  if (wx && capabilities?.payments && Array.isArray(wechat?.channels) && wechat.channels.includes(wx) &&
      !(app && wechat.sandbox))
    methods.push({ id: 'wechat', name: '微信支付', channel: wx });
  else if (client === 'mp-weixin' && capabilities?.sandbox)
    methods.push({ id: 'test', name: '微信支付（模拟）', simulated: true });
  // #endif

  // The server shares a method list across clients, including sandbox methods.
  if (client === 'mp-weixin') return methods;
  // #ifndef MP-WEIXIN
  const alipay = list.find((m) => m?.id === 'alipay');
  const ali = { mobile: 'wap', 'alipay-browser': 'wap', desktop: 'page', app: 'app' }[client];
  if (ali && alipay?.mode === 'gateway' && (app || typeof alipay.sandbox === 'boolean') &&
      Array.isArray(alipay.channels) && alipay.channels.includes(ali) &&
      !(app && alipay.sandbox))
    methods.push({
      id: 'alipay', name: alipay.sandbox ? '支付宝（沙箱）' : '支付宝',
      channel: ali, sandbox: !!alipay.sandbox,
    });
  if (ali && alipay?.mode === 'simulated' && capabilities?.sandbox)
    methods.push({ id: 'alipay', name: '支付宝（模拟）', simulated: true });
  // #endif
  return methods;
}

// A redirect, a cancelled native dialog or a timeout cannot establish whether money moved.
export function retryPayments(methods, provider, state) {
  if (!supportsWallet(provider)) return [];
  let unpaid = false;
  // #ifndef H5
  if (provider === 'wechat' && state === 'NOT_FOUND')
    return methods.filter((m) => m.id === 'wechat' && m.channel === 'app' && !m.simulated && !m.sandbox);
  unpaid = provider === 'wechat' && state === 'NOTPAY';
  // #endif
  // #ifndef MP-WEIXIN
  if (provider === 'alipay') unpaid = ['WAIT_BUYER_PAY', 'NOT_FOUND'].includes(state);
  // #endif
  return unpaid ? methods.filter((m) => m.id === provider && !m.simulated && m.channel) : [];
}

export function pendingPayment(row, buyer, now) {
  if (!buyer || row?.buyer !== buyer || !/^[\w-]{1,96}$/.test(row?.id || '') ||
      !supportsWallet(row?.method) || !Number.isSafeInteger(row.at) ||
      (row.total_cents !== undefined && (!Number.isSafeInteger(row.total_cents) || row.total_cents <= 0)) ||
      row.at > now || now - row.at > 3600000) return null;
  return row;
}

// #ifdef H5
export function alipayForm(trade, order, channel, sandbox, site) {
  const gateway = sandbox
    ? 'https://openapi-sandbox.dl.alipaydev.com/gateway.do'
    : 'https://openapi.alipay.com/gateway.do';
  const expected = { wap: 'QUICK_WAP_WAY', page: 'FAST_INSTANT_TRADE_PAY' }[channel];
  const { action, fields } = trade?.form || {};
  const error = new Error('支付宝收银信息与订单不一致，请刷新订单');
  if (!expected || trade?.method !== 'alipay' || trade.order_id !== order.id || trade.channel !== channel ||
      trade.mode !== 'gateway' || typeof sandbox !== 'boolean' || trade.sandbox !== sandbox ||
      !Number.isSafeInteger(order.total_cents) || order.total_cents <= 0 ||
      trade.amount_cents !== order.total_cents || action !== gateway ||
      !fields?.sign || !/^\d{16}$/.test(fields.app_id) || fields.sign_type !== 'RSA2' ||
      fields.method !== 'alipay.trade.' + channel + '.pay') throw error;
  const allowed = ['app_id', 'method', 'charset', 'format', 'sign_type', 'version',
    'timestamp', 'sign', 'notify_url', 'return_url', 'biz_content'];
  if (Object.entries(fields).some(([key, value]) => !allowed.includes(key) || typeof value !== 'string')) throw error;
  let biz;
  try { biz = JSON.parse(fields.biz_content); } catch { throw error; }
  let origin;
  try { origin = new URL(fields.return_url).origin; } catch { throw error; }
  if (site !== origin && !/^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(site)) throw error;
  const back = origin + '/pages/liyun-work/customer?tab=orders&orderId=' + encodeURIComponent(order.id);
  if (!origin.startsWith('https://') || fields.return_url !== back ||
      fields.notify_url !== origin + '/mall-api/payments/alipay/notify' ||
      (channel === 'wap' && (biz?.quit_url !== back || !/^\d{16}$/.test(biz?.seller_id)))) throw error;
  const amount = Math.floor(order.total_cents / 100) + '.' + String(order.total_cents % 100).padStart(2, '0');
  if (!trade.trade_no || biz?.out_trade_no !== trade.trade_no || biz.product_code !== expected ||
      biz.total_amount !== amount) throw error;
  return { action, fields };
}
// #endif

export function cover(item, endpoint) {
  const url = item.images?.[0]?.url;
  if (typeof url === 'string' && /^\/mall-api\/media\/[A-Za-z0-9_-]+$/.test(url)) {
    return (endpoint || '/mall-api').replace(/\/mall-api$/, '') + url;
  }
  if (item.kind === 'water') return '/static/liyun/water-refill-display.jpg';
  if (item.name?.includes('蜂蜜')) return '/static/liyun/honey-bottle-display.jpg';
  if (item.name?.includes('茶')) return '/static/liyun/tea-product.jpg';
  return '/static/liyun/peaks.jpg';
}
