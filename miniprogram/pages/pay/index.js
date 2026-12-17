// 收银台（2026-11-27）：微信支付 / 支付宝 / 银行卡，按服务端开通的方式显示。
const api = require('../../utils/api'), v = require('../../utils/view'), pay = require('../../utils/payment');
const LABELS = { wechat: '微信支付', alipay: '支付宝付款', bankcard: '银行卡付款' };
Page({
  data: { loading: true, error: '', notice: '', order: null, methods: [], method: '', cards: [], cardIndex: 0, busy: false,
    challenge: null, smsCode: '', alipay: null, paid: false, buttonText: '付款', isApp: false },
  onLoad(query) { this.orderId = query.id; this.setData({ isApp: api.isApp() }); },
  async onShow() {
    try {
      await getApp().requireUser();
      const caps = getApp().globalData.capabilities;
      if (!caps || !Object.keys(caps).length) await getApp().bootstrap();
      await this.load();
    } catch (e) { if (e.message && e.message.includes('登录')) { getApp().goLogin(); return; } v.feedback(this, e); }
  },
  async load() {
    const order = v.order(await api.get('/orders/' + encodeURIComponent(this.orderId)));
    const methods = pay.methods();
    const method = methods.some(m => m.id === this.data.method) ? this.data.method : (methods[0] ? methods[0].id : '');
    this.setData({ order, methods, method, loading: false, error: '', paid: order.status !== 'pending_payment' });
    if (methods.some(m => m.id === 'bankcard')) await this.loadCards();
    this.label();
  },
  async loadCards() {
    try { const cards = v.rows(await pay.cards()); this.setData({ cards, cardIndex: Math.min(this.data.cardIndex, Math.max(0, cards.length - 1)) }); }
    catch (e) { this.setData({ cards: [] }); }
  },
  label() {
    const d = this.data;
    let text = (LABELS[d.method] || '付款') + ' ¥' + (d.order ? d.order.total_text : '');
    if (d.method === 'bankcard' && !d.cards.length) text = '添加银行卡';
    else if (d.method === 'bankcard' && d.challenge) text = '确认付款';
    else if (d.method === 'wechat' && d.isApp) text = '跳转微信小程序付款';
    this.setData({ buttonText: text });
  },
  choose(e) { this.setData({ method: e.currentTarget.dataset.id, challenge: null, smsCode: '', alipay: null, error: '', notice: '' }); this.label(); },
  chooseCard(e) { this.setData({ cardIndex: Number(e.currentTarget.dataset.index), challenge: null, smsCode: '', notice: '' }); this.label(); },
  addCard() { v.navigate('/pages/bankcards/index'); },
  smsInput(e) { this.setData({ smsCode: e.detail.value }); },
  confirm(title, content) { return new Promise(resolve => wx.showModal({ title, content, confirmText: '确认付款', success: r => resolve(!!r.confirm), fail: () => resolve(false) })); },
  async submit() {
    const d = this.data, id = this.orderId;
    if (d.busy || !d.method) return;
    if (d.method === 'bankcard' && !d.cards.length) { this.addCard(); return; }
    this.setData({ busy: true, error: '', notice: '' });
    try {
      if (d.method === 'wechat') {
        const out = await api.pay(id);
        if (out && out.launched) { this.setData({ busy: false, notice: '已跳转微信小程序付款，付完回到这里点「刷新状态」。' }); return; }
        return this.done();
      }
      if (d.method === 'alipay') {
        const trade = await pay.alipayCreate(id);
        if (trade.mode === 'simulated') {
          const ok = await this.confirm(trade.title || '支付宝收银台（模拟）', '应付 ¥' + v.money(trade.amount_cents) + '\n' + (trade.note || ''));
          if (!ok) { this.setData({ busy: false }); return; }
          await pay.alipayConfirm(id, trade.trade_no);
          return this.done();
        }
        this.setData({ alipay: trade, busy: false });
        return;
      }
      const card = d.cards[d.cardIndex];
      if (!d.challenge) {
        const started = await pay.cardPay(id, card.id);
        this.setData({ challenge: started, smsCode: '', busy: false, notice: '验证码已发送至 ' + started.card.phone_masked + '。' + started.sms_note + '：' + started.sandbox_code });
        this.label();
        return;
      }
      if (!/^\d{6}$/.test(String(d.smsCode).trim())) { this.setData({ busy: false, error: '请输入 6 位验证码' }); return; }
      await pay.cardConfirm(id, d.challenge.trade_no, d.challenge.challenge_id, String(d.smsCode).trim());
      return this.done();
    } catch (e) { v.feedback(this, e); }
  },
  async alipayDone() {
    this.setData({ busy: true, error: '' });
    try {
      const order = await pay.alipayRefresh(this.orderId);
      if (order.status === 'paid' || order.paid_at) return this.done();
      this.setData({ busy: false, notice: '还没有收到支付宝的付款结果。如已付款，请稍等几秒再点一次。' });
    } catch (e) { v.feedback(this, e); }
  },
  async refresh() { this.setData({ busy: true }); try { await this.load(); this.setData({ busy: false }); } catch (e) { v.feedback(this, e); } },
  done() {
    this.setData({ paid: true, busy: false, notice: '付款成功，订单状态以服务端记录为准。', challenge: null, alipay: null });
    if (wx.vibrateShort) wx.vibrateShort({ type: 'light' });
  },
  orders() { wx.redirectTo({ url: '/pages/orders/index?id=' + encodeURIComponent(this.orderId), fail: () => wx.navigateBack() }); },
});
