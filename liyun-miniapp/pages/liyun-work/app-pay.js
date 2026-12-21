// These are the public mobile application IDs registered for the signed Android build.
// Do not fall back to a mini-program AppID or a website application.
function appId(method) {
  if (method === 'wechat') return String(import.meta.env?.SHOPRO_ANDROID_WX_APP_ID || '').trim();
  if (method === 'alipay') return String(import.meta.env?.SHOPRO_ANDROID_ALIPAY_APP_ID || '').trim();
  return '';
}

const provider = { wechat: 'wxpay', alipay: 'alipay' };
export async function installedPayments(methods) {
  if (!methods.length || uni.getSystemInfoSync?.()?.platform !== 'android') return [];
  const configured = methods.filter((m) =>
    m.channel === 'app' && !m.simulated && !m.sandbox && appId(m.id));
  if (!configured.length) return [];
  const info = await new Promise((resolve) => {
    uni.getProvider({ service: 'payment', success: resolve, fail: () => resolve(null) });
  }).catch(() => null);
  if (!Array.isArray(info?.provider)) return [];
  return configured.filter(({ id }) => {
    const name = provider[id];
    const detail = Array.isArray(info.providers) && info.providers.find((p) => p.id === name);
    return info.provider.includes(name) && detail?.isAppExist !== false;
  });
}

const text = (value) => typeof value === 'string' && value.trim().length > 0;
function wechatInfo(result) {
  const params = result.payment_params;
  if (result.mode !== 'app' || result.provider !== 'wechatpay' || result.status !== 'pending_payment' ||
      !params || params.appid !== appId('wechat') || params.package !== 'Sign=WXPay' ||
      ![params.partnerid, params.prepayid, params.nonceStr, params.sign].every(text) ||
      !/^[1-9]\d{9}$/.test(params.timeStamp)) return null;
  // Android's wxpay SDK uses different field names from wx.requestPayment.
  return {
    appid: params.appid, partnerid: params.partnerid, prepayid: params.prepayid,
    package: params.package, noncestr: params.nonceStr, timestamp: Number(params.timeStamp), sign: params.sign,
  };
}

function alipayInfo(result) {
  if (result.method !== 'alipay' || result.mode !== 'gateway' || result.channel !== 'app' ||
      result.sandbox !== false || result.app_id !== appId('alipay') ||
      !text(result.trade_no) || !text(result.order_info)) return null;
  // Inspect a copy of the signed form. Re-encoding or sorting it can invalidate the signature.
  const fields = Object.create(null);
  try {
    for (const pair of result.order_info.split('&')) {
      const separator = pair.indexOf('=');
      const name = pair.slice(0, separator);
      if (separator <= 0 || !/^[a-z_]+$/.test(name) || name in fields) return null;
      fields[name] = decodeURIComponent(pair.slice(separator + 1).replace(/\+/g, ' '));
    }
    const biz = JSON.parse(fields.biz_content);
    const cents = result.amount_cents;
    const amount = Math.floor(cents / 100) + '.' + String(cents % 100).padStart(2, '0');
    if (fields.method !== 'alipay.trade.app.pay' || fields.app_id !== result.app_id ||
        fields.sign_type !== 'RSA2' || !text(fields.sign) || biz?.product_code !== 'QUICK_MSECURITY_PAY' ||
        biz.out_trade_no !== result.trade_no || biz.total_amount !== amount) return null;
    return result.order_info;
  } catch {
    return null;
  }
}

export function appPayment(result, order, method) {
  const valid = result?.order_id === order.id && result.amount_cents === order.total_cents &&
    !result.sandbox && appId(method);
  const orderInfo = valid && (method === 'wechat' ? wechatInfo(result) : alipayInfo(result));
  if (!orderInfo) throw new Error('收银信息与应用或订单不一致，请刷新核对');
  return { provider: provider[method], orderInfo };
}

export function openAppPayment(payment) {
  // Some Android launchers may not deliver a callback. A timeout only triggers a status check.
  return new Promise((resolve) => {
    const timer = setTimeout(finish, 120000);
    function finish() {
      clearTimeout(timer);
      resolve();
    }
    try {
      uni.requestPayment({ ...payment, success: finish, fail: finish });
    } catch {
      finish();
    }
  });
}
