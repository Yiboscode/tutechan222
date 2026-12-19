// Mini Program does not provide Web Crypto consistently. This synchronous SHA-256
// implementation takes percent-encoded ASCII, so H5 and WeChat use the same storage key.
// Neither the bearer ticket nor customer/staff details are written to storage.
const round = [
  0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
  0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
  0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
  0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
  0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
  0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
  0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
  0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2,
];
const rotate = (word, n) => (word >>> n) | (word << (32 - n));
function fingerprint(fields) {
  const input = encodeURIComponent(JSON.stringify(fields));
  const size = Math.ceil((input.length + 9) / 64) * 64;
  const bytes = new DataView(new ArrayBuffer(size));
  for (let i = 0; i < input.length; i++) bytes.setUint8(i, input.charCodeAt(i));
  bytes.setUint8(input.length, 128);
  bytes.setUint32(size - 4, input.length * 8);
  const state = new Uint32Array([
    0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19,
  ]);
  const w = new Uint32Array(64);
  for (let offset = 0; offset < size; offset += 64) {
    for (let i = 0; i < 16; i++) w[i] = bytes.getUint32(offset + 4 * i);
    for (let i = 16; i < 64; i++) {
      const x = w[i - 15], y = w[i - 2];
      w[i] = w[i - 16] + (rotate(x,7) ^ rotate(x,18) ^ (x >>> 3)) +
        w[i - 7] + (rotate(y,17) ^ rotate(y,19) ^ (y >>> 10));
    }
    let [a,b,c,d,e,f,g,h] = state;
    for (let i = 0; i < 64; i++) {
      const t = h + (rotate(e,6) ^ rotate(e,11) ^ rotate(e,25)) +
        ((e & f) ^ (~e & g)) + round[i] + w[i];
      const u = (rotate(a,2) ^ rotate(a,13) ^ rotate(a,22)) + ((a & b) ^ (a & c) ^ (b & c));
      h = g; g = f; f = e; e = (d + t) >>> 0;
      d = c; c = b; b = a; a = (t + u) >>> 0;
    }
    [a,b,c,d,e,f,g,h].forEach((value, i) => { state[i] += value; });
  }
  return Array.from(state, (v) => v.toString(16).padStart(8,'0')).join('');
}

export function counterScope(endpoint, person, user) {
  // /work/me does not contain store_id. /auth/me is authoritative for the actual store.
  if (!person?.online || !person.id || user?.id !== person.id || user.role !== person.role ||
      !['store', 'rider'].includes(user.role)) throw new Error('登录身份已改变，请重新查验');
  const area = user.role === 'store' ? user.store_id : user.city_id;
  if (!area) throw new Error('未确定核销范围，请重新登录');
  return 'liyun.redemption.v1.' + fingerprint([endpoint || 'same-origin', user.id, user.role, area]);
}

const validCount = (n) => Number.isInteger(n) && n >= 1 && n <= 100;
const validKey = (s) => typeof s === 'string' && /^[A-Za-z0-9_-]{8,128}$/.test(s);
const changed = '交付记录已变化，请重新查验';
export const uncertain = '上次核销结果未确认，请先刷新核销记录，核对实际交付后再决定是否用原码重试。';

export function redemptionJournal(storage, scope) {
  if (!scope) throw new Error('请重新加载核销信息');
  function read() {
    const row = storage.get(scope);
    if (row === undefined || row === null || row === '') return null;
    if (!validKey(row.key) || !validCount(row.quantity) || !Number.isSafeInteger(row.at) ||
        !/^[a-f0-9]{64}$/.test(row.tag)) throw new Error('交付记录无法读取，请联系管理员核对核销记录');
    return row;
  }
  function inspect(code) {
    const pending = read();
    if (pending && fingerprint([scope, pending.key, code]) !== pending.tag)
      throw new Error('此码与待核对的交付不一致。请先核对上一笔记录，不要用新码重试。');
    return pending;
  }
  function close(key) {
    if (read()?.key !== key) throw new Error(changed);
    storage.remove(scope);
    if (read()) throw new Error('交付记录更新失败，请重新核对');
  }
  async function submit({ code, quantity, retry, newKey, person, request }) {
    if (!validCount(quantity) || !/^[A-Za-z0-9_-]{4,40}$/.test(code)) throw new Error('请核对票码和数量');
    const prior = inspect(code);
    if (prior ? retry !== prior.key || quantity !== prior.quantity : !!retry) throw new Error(changed);
    const key = prior ? prior.key : newKey();
    if (!validKey(key)) throw new Error('未能生成交付编号，请重试');
    if (!prior) {
      // Persist before sending. A failed write must not leave a debit without its retry key.
      storage.set(scope, { key, quantity, at: Date.now(), tag: fingerprint([scope, key, code]) });
      const saved = inspect(code);
      if (saved?.key !== key || saved.quantity !== quantity) throw new Error('无法保存交付编号，未发起核销');
    }
    let receipt;
    try {
      receipt = await request('/staff/water-tickets/redeem', { code, quantity, idempotency_key: key });
    } catch (error) {
      // Only definitive rejections of a fresh transaction can release a pending slot.
      if (!prior && [400,403,404,409].includes(error.status) &&
          ['HOLDER_CODE','HOLDER_CODE_EXPIRED','TICKET_SELF','NO_TICKETS','TICKET_STAFF'].includes(error.code))
        close(key);
      throw error;
    }
    if (!receipt?.batch_id || receipt.quantity !== quantity ||
        receipt.staff?.id !== person.id || receipt.staff?.role !== person.role)
      throw new Error(uncertain);
    close(key);
    return receipt;
  }
  return { read, inspect, close, submit };
}
