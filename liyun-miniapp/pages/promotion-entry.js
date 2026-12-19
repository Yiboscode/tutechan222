// Keep business codes in memory only. The numeric launch scene identifies a WeChat
// entry channel. Only the query's scene (or a configured ordinary QR link) is a code.
const life = 10 * 60 * 1000;
const home = 'pages/liyun-shop/home';
const hub = 'pages/liyun-work/index';
export const destinations = { c: home, r: hub, s: hub, h: hub, t: hub, w: hub };
export const entryTitles = {
  r: '推荐注册', s: '绑定专属业务员', h: '电子水票', t: '纸质水票', w: '旧版门店码已停用',
};

function decode(value) {
  if (typeof value !== 'string' || value.length > 512) return '';
  try {
    for (let n = 0; n < 2 && value.includes('%'); n++) value = decodeURIComponent(value);
    return value;
  } catch {
    return '';
  }
}

export function sampleTicket(code) {
  // mock/water.js uses an uppercase timestamp and a five-character suffix.
  return /^[PH]-[0-9A-Z]{13}$/.test(code);
}

export function parsePromotion(query, api = import.meta.env?.SHOPRO_WORK_API) {
  if (!query || (query.scene != null && query.q != null)) return null;
  let raw = decode(query.scene);
  if (query.q != null) {
    const link = decode(query.q).match(/^https:\/\/([^/?#]+)\/mall-api\/qr\/([crshtw])\/([A-Za-z0-9_-]{4,40})$/);
    const configured = String(api || '').match(/^https:\/\/([^/?#]+)(?:\/|$)/i)?.[1];
    const hosts = configured ? [configured.toLowerCase()] : ['liyunzp.ltd', 'www.liyunzp.ltd'];
    if (!link || !hosts.includes(link[1].toLowerCase())) return null;
    raw = link[2] + '=' + link[3];
  }
  const match = raw.match(/^([crshtw])=([A-Za-z0-9_-]{4,40})$/);
  if (!match || (match[1] === 'c' && match[2] !== 'home') || sampleTicket(match[2])) return null;
  return { prefix: match[1], code: match[2] };
}

let pending, ticket, revision = 0;
export function receivePromotion(query, now = Date.now()) {
  if (query?.scene == null && query?.q == null) return;
  const parsed = parsePromotion(query);
  revision++;
  ticket = null;
  pending = parsed && parsed.prefix !== 'c' ? { ...parsed, revision, expires: now + life } : null;
}
export function isCurrent(entry, now = Date.now()) {
  return !!entry && revision === entry.revision && entry.expires > now;
}
export function pendingPage() {
  return isCurrent(pending) ? destinations[pending.prefix] : null;
}
export function takePromotion(now = Date.now()) {
  const result = pending;
  pending = null;
  return isCurrent(result, now) ? result : null;
}
export function clearPromotion(entry) {
  if (entry?.revision === revision) {
    pending = ticket = null;
    revision++;
  }
}

function validate(entry, online) {
  if (!online) throw new Error('请先连接业务后台');
  if (!isCurrent(entry)) throw new Error('当前码已失效，请重新扫码');
}
export async function registerReferral(entry, online, fields, request) {
  validate(entry, online);
  if (entry.prefix !== 'r') throw new Error('请扫描推荐码');
  const { username, password, name, phone } = fields;
  if (!username.trim() || !password || !name.trim() || !phone.trim())
    throw new Error('请填写账号、密码、姓名和手机号');
  return request('/auth/register', {
    username: username.trim(), password, name: name.trim(), phone: phone.trim(), referral_code: entry.code,
  }, 'POST', true);
}
export async function bindCustomer(entry, person, request) {
  validate(entry, person?.online);
  if (entry.prefix !== 's' || person.role !== 'user') throw new Error('请用会员账号扫描客户码');
  const response = await request('/marketing/bind', { code: entry.code });
  const labels = { bound: '绑定成功', already: '已绑定该业务员', kept: '已保留原业务员' };
  if (!Object.prototype.hasOwnProperty.call(labels, response?.status)) throw new Error('绑定结果未确认，请稍后重试');
  return labels[response.status];
}
export function prepareTicket(entry, person) {
  validate(entry, person?.online);
  if (!['h', 't'].includes(entry.prefix) || !['rider', 'store'].includes(person.role))
    throw new Error('请用门店或送水员账号扫描水票');
  ticket = { ...entry, id: person.id };
}
export function takeTicket(person) {
  const result = ticket;
  ticket = null;
  if (!isCurrent(result) || !person?.online || result.id !== person.id) return null;
  clearPromotion(result);
  return { text: result.prefix + '=' + result.code, kind: result.prefix === 't' ? 'paper' : 'electronic' };
}
