/**
 * Printed paper water tickets (纸质水票).
 *
 * Every printed ticket carries its own code (scene t=<code>). Delivery staff, the issuing store
 * or an administrator scan it when the bucket is handed over; the server redeems each ticket
 * exactly once and rejects a second scan (for example a photocopy) with the earlier time and person.
 */
const api = require('./api');
const scene = require('./scene');

const STAFF = ['rider', 'store', 'admin'];

function isStaff(user) { return !!user && STAFF.includes(user.role); }

function scan() {
  return new Promise((resolve, reject) => wx.scanCode({
    onlyFromCamera: false,
    scanType: ['wxCode', 'qrCode'],
    success: resolve,
    fail: e => reject(new Error(String(e.errMsg || '').includes('cancel') ? '已取消扫码' : (e.errMsg || '扫码未完成'))),
  }));
}

function ask(title, content, confirmText) {
  return new Promise(resolve => wx.showModal({ title, content, confirmText: confirmText || '确定', success: r => resolve(!!r.confirm), fail: () => resolve(false) }));
}

/** Preview the ticket, ask for confirmation, then redeem. Resolves null when the user backs out. */
async function redeemCode(code) {
  const info = await api.get('/paper-tickets/lookup?' + api.query({ code }));
  const t = info.ticket || {};
  if (!info.can_redeem) throw new Error(info.reason || '这张水票不能核销');
  const ok = await ask('核销纸质水票', '编号 ' + t.serial + '\n' + t.product_name + '\n' + t.store_name + '\n\n确认已送达 1 桶并核销这张水票？', '确认核销');
  if (!ok) return null;
  return api.post('/paper-tickets/redeem', { code });
}

/** Open the camera, accept only paper ticket codes. */
async function scanAndRedeem() {
  const hit = scene.fromScan(await scan());
  if (!hit || hit.type !== 'paper') throw new Error('这不是本平台打印的纸质水票二维码');
  return redeemCode(hit.code);
}

/** Text for the page notice after a scan. */
function resultText(out) {
  if (!out) return '';
  const t = out.ticket || {};
  return out.already ? (out.message || '这张水票此前已由您核销，无需重复送水') : '已核销纸质水票 ' + t.serial + '（' + t.product_name + '）';
}

module.exports = { STAFF, isStaff, scan, redeemCode, scanAndRedeem, resultText };
