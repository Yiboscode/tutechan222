const api = require('./utils/api');
const scene = require('./utils/scene');
const SALES_KEY = 'mall_sales_code';
App({
  globalData: { user: null, cities: [], communities: [], config: {}, capabilities: {}, referralCode: '', salesCode: '', ticketCode: '', paperCode: '', holderCode: '' },
  onLaunch(options) { this.capture(options); },
  onShow(options) { this.capture(options); },
  // Remember codes brought in by a scanned mini program code, a plain QR code or a share link.
  capture(options) {
    const hit = scene.parse(options);
    if (!hit) return;
    if (hit.type === 'referral') this.globalData.referralCode = hit.code;
    else if (hit.type === 'ticket') this.globalData.ticketCode = hit.code;
    // A printed paper ticket scanned with the WeChat camera; staff confirm redemption on the water page.
    else if (hit.type === 'paper') this.globalData.paperCode = hit.code;
    // A customer's ticket code opened with the WeChat camera by store or rider staff.
    else if (hit.type === 'holder') this.globalData.holderCode = hit.code;
    else if (hit.type === 'customer') {
      this.globalData.salesCode = hit.code;
      try { wx.setStorageSync(SALES_KEY, hit.code); } catch (e) { /* kept in memory */ }
      if (api.token()) this.bindSales();
    }
  },
  pendingSalesCode() {
    let stored = '';
    try { stored = wx.getStorageSync(SALES_KEY) || ''; } catch (e) { stored = ''; }
    return this.globalData.salesCode || stored;
  },
  clearSalesCode() {
    this.globalData.salesCode = '';
    try { wx.removeStorageSync(SALES_KEY); } catch (e) { /* nothing stored */ }
  },
  // A customer code scanned before logging in is applied once an account is available.
  async bindSales() {
    const code = this.pendingSalesCode();
    if (!code || !api.token() || this.binding || this.globalData.user?.must_change_password) return null;
    this.binding = true;
    try {
      const result = await api.post('/marketing/bind', { code });
      this.clearSalesCode();
      if (result && result.status === 'bound' && result.sales_user) wx.showToast({ title: '已绑定专属顾问 ' + result.sales_user.name, icon: 'none' });
      return result;
    } catch (e) {
      // Invalid codes and non-consumer accounts are final; network errors keep the code for the next launch.
      if (e.status && e.status !== 401 && e.status < 500) this.clearSalesCode();
      return null;
    } finally {
      this.binding = false;
    }
  },
  async bootstrap() {
    const data = await api.get('/bootstrap');
    Object.assign(this.globalData, data);
    if (api.token()) {
      try { this.globalData.user = (await api.get('/auth/me')).user; }
      catch (e) { if (e.status === 401) { api.clearSession(); this.globalData.user = null; } else throw e; }
    }
    if (this.globalData.user && this.pendingSalesCode()) this.bindSales();
    return this.globalData;
  },
  async requireUser() {
    if (!this.globalData.user || !api.token()) await this.bootstrap();
    if (!this.globalData.user || this.globalData.user.must_change_password) {
      throw new Error(this.globalData.user ? '请先修改临时密码' : '请先登录商城账号');
    }
    return this.globalData.user;
  },
  // Navigate to login with a fallback: if the page stack is full (navigateTo fails),
  // switch to the me tab where the user can tap "登录 / 注册".
  goLogin() {
    wx.navigateTo({ url: '/pages/login/index', fail: () => wx.switchTab({ url: '/pages/me/index' }) });
  },
});
