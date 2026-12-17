/**
 * Codes carried into the mini program.
 *
 *   c=home      公司推广码（不绑定个人）
 *   r=<code>    推荐码：注册时自动填入，成为该业务员的直属成员
 *   s=<code>    客户码：进入商城并绑定专属业务员，消费计入其业绩
 *   w=<code>    门店水票核销码
 *   t=<code>    纸质水票（每张票一个码，由送水员/门店扫码核销）
 *   h=<code>    客户出示的水票核销码（几分钟有效，由门店/送水员扫码核销）
 *   w=<code>    旧的门店核销码（2026-11-27 停用，扫到时只提示新流程）
 *
 * Sources: the `scene` of a mini program code, the `q` URL of a plain QR code
 * (…/mall-api/qr/<type>/<code>), the result of wx.scanCode, or share links
 * (?referral_code= / ?sales_code=).
 */
const TYPES = { c: 'company', r: 'referral', s: 'customer', w: 'ticket', t: 'paper', h: 'holder' };
const CODE = '[A-Za-z0-9_-]{4,40}';

function decode(value) {
  let text = String(value == null ? '' : value);
  for (let i = 0; i < 2 && /%[0-9A-Fa-f]{2}/.test(text); i++) {
    try { text = decodeURIComponent(text); } catch (e) { break; }
  }
  return text.trim();
}

function fromScene(raw) {
  const match = new RegExp('^([crswth])=(' + CODE + ')$').exec(decode(raw));
  return match ? { type: TYPES[match[1]], code: match[2] } : null;
}

function fromUrl(raw) {
  const text = decode(raw);
  if (!text) return null;
  let match = new RegExp('/mall-api/qr/([crswth])/(' + CODE + ')').exec(text);
  if (match) return { type: TYPES[match[1]], code: match[2] };
  match = /[?&]scene=([^&#]+)/.exec(text);
  return match ? fromScene(match[1]) : null;
}

function valid(code) { return new RegExp('^' + CODE + '$').test(String(code || '')); }

/** Launch options, App onShow options or a page's onLoad query. */
function parse(options) {
  const query = (options && options.query) || options || {};
  return fromScene(query.scene) || fromUrl(query.q)
    || (valid(query.referral_code) ? { type: 'referral', code: String(query.referral_code) } : null)
    || (valid(query.sales_code) ? { type: 'customer', code: String(query.sales_code) } : null)
    || (valid(query.ticket_code) ? { type: 'ticket', code: String(query.ticket_code) } : null);
}

/** wx.scanCode result: a mini program code reports `path`, a plain QR code reports `result`. */
function fromScan(result) {
  if (!result) return null;
  return fromUrl(result.path) || fromScene(result.result) || fromUrl(result.result);
}

module.exports = { parse, fromScan, fromScene, fromUrl, TYPES };
