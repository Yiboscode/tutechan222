// 银行卡管理（2026-11-27，当前为模拟功能：验证码直接显示，不发短信、不扣款）。
const v = require('../../utils/view'), pay = require('../../utils/payment');
Page({
  data: { loading: true, error: '', notice: '', cards: [], maxCards: 5, adding: false, form: { card_number: '', holder_name: '', phone: '' },
    pending: null, code: '', busy: false },
  async onShow() {
    try { await getApp().requireUser(); await this.load(); }
    catch (e) { if (e.message && e.message.includes('登录')) { getApp().goLogin(); return; } v.feedback(this, e); }
  },
  async load() { const data = await pay.cards(); this.setData({ cards: v.rows(data), maxCards: data.max_cards || 5, loading: false, error: '' }); },
  toggle() { this.setData({ adding: !this.data.adding, pending: null, code: '', error: '' }); },
  field(e) { this.setData({ ['form.' + e.currentTarget.dataset.key]: e.detail.value }); },
  codeInput(e) { this.setData({ code: e.detail.value }); },
  async bind() {
    const f = this.data.form;
    if (!/^[\d\s]{16,23}$/.test(f.card_number) || !f.holder_name.trim() || !f.phone.trim()) { this.setData({ error: '请填写完整的卡号、持卡人姓名和银行预留手机号' }); return; }
    this.setData({ busy: true, error: '', notice: '' });
    try {
      const out = await pay.bindCard({ card_number: f.card_number, holder_name: f.holder_name.trim(), phone: f.phone.trim() });
      this.setData({ pending: out, busy: false, notice: '验证码已发送至 ' + out.card.phone_masked + '。' + out.sms_note + '：' + out.sandbox_code });
    } catch (e) { v.feedback(this, e); }
  },
  async verify() {
    const p = this.data.pending;
    if (!/^\d{6}$/.test(String(this.data.code).trim())) { this.setData({ error: '请输入 6 位验证码' }); return; }
    this.setData({ busy: true, error: '' });
    try {
      await pay.verifyCard(p.card.id, p.challenge_id, String(this.data.code).trim());
      this.setData({ busy: false, adding: false, pending: null, code: '', form: { card_number: '', holder_name: '', phone: '' }, notice: '银行卡已绑定。' });
      await this.load();
    } catch (e) { v.feedback(this, e); }
  },
  async remove(e) {
    if (!await v.confirm('解除绑定这张银行卡？')) return;
    try { await pay.removeCard(e.currentTarget.dataset.id); this.setData({ notice: '已解除绑定。' }); await this.load(); } catch (err) { v.feedback(this, err); }
  },
});
