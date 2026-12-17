/**
 * 电子水票核销（2026-11-27）：只由门店或送水员核销，顾客和平台管理员不能核销。
 *
 * 顾客在「社区订水 → 我的水票 → 出示核销码」出示几分钟有效的二维码（scene h=<code>）；
 * 门店（本门店水票）或送水员（本城市各门店水票）扫码，确认桶数后核销。
 * 纸质水票（t=<code>）仍由 utils/paper.js 处理；同一个「扫码核销水票」按钮两种都能识别。
 */
const api = require('./api');
const scene = require('./scene');
const paper = require('./paper');

const STAFF = ['store', 'rider'];
function isStaff(user) { return !!user && STAFF.includes(user.role); }

function scan() {
  return new Promise((resolve, reject) => wx.scanCode({
    onlyFromCamera: false, scanType: ['qrCode', 'wxCode'], success: resolve,
    fail: e => reject(new Error(String(e.errMsg || '').includes('cancel') ? '已取消扫码' : (e.errMsg || '扫码未完成'))),
  }));
}

function ask(title, content, confirmText) {
  return new Promise(resolve => wx.showModal({ title, content, confirmText: confirmText || '确定', success: r => resolve(!!r.confirm), fail: () => resolve(false) }));
}

function typeQuantity(max) {
  return new Promise(resolve => wx.showModal({ title: '本次核销桶数', editable: true, placeholderText: '1 至 ' + max,
    success: r => { const n = Number(String(r.content || '').trim()); resolve(r.confirm && Number.isInteger(n) && n >= 1 && n <= max ? n : 0); },
    fail: () => resolve(0) }));
}

/** 选择本次核销桶数：6 桶以内直接选，更多时可手动输入。0 表示取消。 */
function askQuantity(max) {
  if (max <= 1) return Promise.resolve(max);
  const shown = Math.min(max, max > 6 ? 5 : 6);
  const items = Array.from({ length: shown }, (_, i) => (i + 1) + ' 桶');
  if (max > 6) items.push('其他数量');
  return new Promise(resolve => wx.showActionSheet({ itemList: items,
    success: r => (r.tapIndex < shown ? resolve(r.tapIndex + 1) : typeQuantity(max).then(resolve)),
    fail: () => resolve(0) }));
}

/** 查询客户核销码 → 选桶数 → 确认 → 核销。用户中途取消时 resolve null。 */
async function redeemCode(code) {
  const info = await api.get('/staff/water-tickets/lookup?' + api.query({ code }));
  if (!info.remaining) throw new Error(info.outside_scope > 0 ? '该客户的水票属于其他门店，不在您的核销范围内' : '该客户没有可核销的水票');
  const quantity = await askQuantity(info.remaining);
  if (!quantity) return null;
  const who = info.customer ? info.customer.name + '（' + info.customer.phone_masked + '）' : '';
  const ok = await ask('核销水票', '客户 ' + who + '\n可核销 ' + info.remaining + ' 张\n\n确认已交付 ' + quantity + ' 桶并核销？核销后不能撤销。', '确认核销');
  if (!ok) return null;
  return api.post('/staff/water-tickets/redeem', { code, quantity, idempotency_key: api.key('staff-redeem') });
}

function inputCode() {
  return new Promise(resolve => wx.showModal({ title: '输入客户核销码', editable: true, placeholderText: '客户「出示核销码」页面上的字符',
    success: r => resolve(r.confirm ? String(r.content || '').trim() : ''), fail: () => resolve('') }));
}

/** 扫一个码：客户电子水票核销码或纸质水票都可以。返回 {kind, out}，取消时 out 为 null。 */
async function scanAny() {
  const hit = scene.fromScan(await scan());
  if (hit && hit.type === 'holder') return { kind: 'holder', out: await redeemCode(hit.code) };
  if (hit && hit.type === 'paper') return { kind: 'paper', out: await paper.redeemCode(hit.code) };
  throw new Error('这不是本平台的水票核销码，请让客户在「社区订水 → 我的水票」点「出示核销码」');
}

function resultText(out) {
  if (!out) return '';
  const name = out.customer ? out.customer.name : '客户';
  return '已核销 ' + out.quantity + ' 桶（' + name + '），该客户在您的核销范围内还剩 ' + out.remaining + ' 张';
}

/** 门店/送水员页面共用：扫码并把结果写到页面的 notice / error。 */
async function scanForPage(page) {
  page.setData({ error: '', notice: '' });
  try {
    const r = await scanAny();
    if (!r.out) return;
    if (r.kind === 'paper') page.setData(r.out.already ? { error: paper.resultText(r.out) } : { notice: paper.resultText(r.out) });
    else page.setData({ notice: resultText(r.out) });
  } catch (e) {
    if (e.message !== '已取消扫码') page.setData({ error: e.message || '水票未能核销' });
  }
}

async function typeForPage(page) {
  const code = await inputCode();
  if (!code) return;
  page.setData({ error: '', notice: '' });
  try { const out = await redeemCode(code); if (out) page.setData({ notice: resultText(out) }); }
  catch (e) { page.setData({ error: e.message || '水票未能核销' }); }
}

module.exports = { STAFF, isStaff, scan, askQuantity, redeemCode, scanAny, resultText, scanForPage, typeForPage };
