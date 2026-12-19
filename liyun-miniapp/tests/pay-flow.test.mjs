import test, { beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';

// Only the uni-app transport and native interfaces are replaced. All channel logic is real.
const calls = [];
let cancelled = false, response, submitted, target, saved;
globalThis.__transport = {
  confirm: async () => !cancelled,
  request: async (...args) => { calls.push(args); return response; },
  path: encodeURIComponent,
  preview: () => false
};
const hooks = registerHooks({
  resolve(specifier, ctx, next) {
    if (specifier === './work.js' && ctx.parentURL?.endsWith('/payments.js')) {
      return { shortCircuit: true, url: 'data:text/javascript,' + encodeURIComponent(
        'export const configured="/mall-api", {confirm,request,path,preview}=globalThis.__transport;') };
    }
    return next(specifier, ctx);
  },
});
const pay = await import('../pages/liyun-work/payments.js');
hooks.deregister();
const order = { id: 'o_123', user_id: 'buyer', total_cents: 1205, status: 'pending_payment' };
beforeEach(() => {
  calls.length = 0; cancelled = false; submitted = target = saved = null;
  const storage = new Map();
  globalThis.uni = {
    setStorageSync: (key, data) => { storage.set(key, data); saved = data; },
    getStorageSync: (key) => storage.get(key),
    getStorageInfoSync: () => ({ keys: [...storage.keys()] }),
    removeStorageSync: (key) => storage.delete(key),
    login: ({success}) => success({code:'mock-auth'}), requestPayment: ({success}) => success({}),
  };
  globalThis.window = {location:{origin:'https://mall.example', assign(url) { target = url; }}};
  globalThis.document = {
    createElement: () => ({ style:{}, children:[], appendChild(el) { this.children.push(el); },
      remove(){}, submit(){submitted=this;} }),
    body:{appendChild(){}},
  };
});
test('拆单付款分别恢复，切换买家和清除其中一单不影响其他记录', async () => {
  for (const [user_id, id] of [['buyer', 'a'], ['buyer', 'b'], ['buyer2', 'a']]) {
    response = { order_id:id, mode:'native', provider:'wechatpay', qr_data_url:'data:image/png;base64,YQ==' };
    await pay.payOrder({ ...order, user_id, id }, { id:'wechat', channel:'native' });
  }
  assert.equal(pay.resumePayment('buyer', 'a').id, 'a');
  assert.equal(pay.resumePayment('buyer', 'b').id, 'b');
  assert.equal(pay.resumePayment('buyer2', 'b'), null);
  pay.clearPayment('a', 'buyer');
  assert.equal(pay.resumePayment('buyer', 'a'), null);
  assert.equal(pay.resumePayment('buyer').id, 'b');
  assert.equal(pay.resumePayment('buyer2').id, 'a');
});
test('取消确认不生成支付单', async () => {
  cancelled = true;
  await pay.payOrder(order,{id:'alipay',name:'支付宝',channel:'wap'});
  assert.equal(calls.length,0);
});
test('手机网页提交支付宝表单，缓存只含查单所需身份，不包含支付签名', async () => {
  const fields = { app_id:'test',method:'alipay.trade.wap.pay',sign_type:'RSA2',sign:'signature',
    biz_content:JSON.stringify({out_trade_no:'T1',total_amount:'12.05',product_code:'QUICK_WAP_WAY'}) };
  response = { trade_no:'T1', amount_cents:1205, sandbox:false, mode:'gateway',
    form:{action:'https://openapi.alipay.com/gateway.do',fields} };
  await pay.payOrder(order,{id:'alipay',name:'支付宝',channel:'wap',sandbox:false});
  assert.deepEqual(calls,[['/orders/o_123/payment/alipay',{channel:'wap'}]]);
  assert.equal(submitted.method.toLowerCase(),'post');
  assert.equal(submitted.action,'https://openapi.alipay.com/gateway.do');
  assert.deepEqual(Object.fromEntries(submitted.children.map(i=>[i.name,i.value])),fields);
  assert.deepEqual(Object.keys(saved).sort(),['at','buyer','id','method']);
  assert.equal(pay.resumePayment('buyer').method,'alipay');
  response = { ...order, paid_at:100 };
  const verified = await pay.refreshPayment('o_123','alipay');
  assert.equal(verified.paid_at,100);
  assert.deepEqual(calls.at(-1),['/orders/o_123/payment/alipay/refresh',{}]);
});
test('微信手机浏览器跳转、电脑二维码和小程序分别走自己的支付方式', async () => {
  response = {order_id:order.id, mode:'h5',provider:'wechatpay',
    h5_url:'https://wx.tenpay.com/cgi-bin/mmpayweb-bin/checkmweb?prepay_id=wx1&sign=demo'};
  await pay.payOrder(order,{ id:'wechat',channel:'h5' });
  assert.deepEqual(calls.at(-1),['/orders/o_123/payment',{mode:'h5'}]);
  assert.ok(target.startsWith(response.h5_url + '&redirect_url='));
  assert.equal(pay.resumePayment('buyer').method,'wechat');
  response = {order_id:order.id, mode:'native',provider:'wechatpay',qr_data_url:'data:image/png;base64,YQ=='};
  assert.equal((await pay.payOrder(order,{id:'wechat',channel:'native'})).qr,response.qr_data_url);
  response = {order_id:order.id, mode:'jsapi',provider:'wechatpay',payment_params:{
    timeStamp:'123', nonceStr:'nonce', package:'prepay_id=wx1', signType:'RSA', paySign:'test'}};
  await pay.payOrder(order,{id:'wechat',channel:'jsapi'});
  assert.deepEqual(calls.at(-2),['/orders/o_123/payment',{mode:'jsapi',wx_code:'mock-auth'}]);
  assert.deepEqual(calls.at(-1),['/orders/o_123/payment/refresh',{}]);
});
test('拒绝把模拟订单或其他订单的返回结果用于真实付款', async () => {
  response={order_id:'o_2',provider:'wechatpay',mode:'native',qr_data_url:'data:image/png;base64,YQ=='};
  await assert.rejects(pay.payOrder(order,{id:'wechat',channel:'native'}));
  response={amount_cents:1205,mode:'simulated',trade_no:'T1'};
  await assert.rejects(pay.payOrder(order,{id:'alipay',name:'支付宝',channel:'wap',sandbox:false}));
  assert.ok(!calls.some(([url])=>url.endsWith('/confirm')));
  assert.equal(submitted,null);
  assert.equal(saved,null);
});

test('小程序取消或未正常返回付款结果时仍要向服务端核实这笔订单', async () => {
  response = { order_id: order.id, mode:'jsapi', provider:'wechatpay', payment_params:{
    timeStamp:'123', nonceStr:'n', package:'prepay_id=wx1', signType:'RSA', paySign:'test' } };
  uni.requestPayment = ({fail}) => {
    response = { ...order, provider_state:'NOTPAY' };
    fail({ errMsg:'requestPayment:fail cancel' });
  };
  const returned = await pay.payOrder(order,{id:'wechat',channel:'jsapi'});
  assert.equal(returned.id, order.id);
  assert.equal(returned.provider_state,'NOTPAY');
  assert.equal(pay.resumePayment(order.user_id).method,'wechat');
  assert.deepEqual(calls,[
    ['/orders/o_123/payment',{mode:'jsapi',wx_code:'mock-auth'}],
    ['/orders/o_123/payment/refresh',{}],
  ]);
});
