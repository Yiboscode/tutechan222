export const ACCOUNT_KEY = 'liyun:account-v1';
export const SELECTED_ADDRESS_KEY = 'liyun:selected-address';
const BALANCE_RECHARGE_TITLE = '余额模拟充值';
const GROWTH_RECHARGE_TITLE = '模拟充值';
const WELCOME_COUPON_RULE = '精选商品可用。此券码仅供本机模拟使用。';
const MEMBER_COUPON_RULE = '精选商品无门槛，领取后 30 天内可模拟使用。';

export const MEMBER_LEVELS = [
  { id: 1, name: '清泉会员', minimum: 0, multiplier: '1' },
  { id: 2, name: '溪谷会员', minimum: 1000, multiplier: '1' },
  { id: 3, name: '云峰会员', minimum: 3000, multiplier: '1.1' },
  { id: 4, name: '臻享会员', minimum: 6000, multiplier: '1.3' },
];

export const MEMBER_OFFERS = [
  {
    id: 'member-5',
    name: '5 元会员见面礼',
    value: 5,
    rule: MEMBER_COUPON_RULE,
  },
  {
    id: 'member-10',
    name: '10 元会员福利券',
    value: 10,
    rule: '精选商品满 199 元可用。领取后 30 天内有效。',
  },
];

export const REWARDS = [
  {
    id: 'coupon-10',
    name: '10 元商城券',
    group: 'coupon',
    cost: 1000,
    value: 10,
    rule: '精选商品满 11 元可用。兑换后可在个人资产查看券码与适用范围。',
  },
  {
    id: 'coupon-20',
    name: '20 元满减券',
    group: 'coupon',
    cost: 2000,
    value: 20,
    rule: '精选商品满 199 元可用。兑换后可在个人资产查看。',
  },
  {
    id: 'coupon-50',
    name: '50 元满减券',
    group: 'coupon',
    cost: 5000,
    value: 50,
    rule: '精选商品满 499 元可用。兑换后可在个人资产查看。',
  },
  {
    id: 'water-case',
    name: '澧沄清泉 520mL × 24 瓶',
    group: 'free',
    cost: 21600,
    size: '520 mL',
    art: 'bottle',
    pack: '24 瓶 / 箱',
    rule: '积分兑换示例，兑换记录可查询。实际配送与库存以上线后的商品说明为准。',
  },
  {
    id: 'water-light',
    name: '澧沄轻饮 330mL',
    group: 'free',
    cost: 14400,
    size: '330 mL',
    art: 'slim',
    pack: '24 瓶 / 箱',
    rule: '小瓶便携装积分换购示例，兑换结果保留在本机。',
  },
  {
    id: 'water-family',
    name: '澧沄家庭饮水装',
    group: 'free',
    cost: 18000,
    size: '4 L',
    art: 'jug',
    pack: '3 件 / 组',
    rule: '积分兑换示例，兑换记录可查询。实际配送与库存以上线后的商品说明为准。',
  },
  {
    id: 'water-125',
    name: '澧沄日用水 12.5L',
    group: 'free',
    cost: 25000,
    size: '12.5 L',
    art: 'drum',
    pack: '10 桶 / 组',
    rule: '提交积分兑换后，可查询模拟兑换记录。',
  },
  {
    id: 'water-15',
    name: '澧沄家庭桶水 15L',
    group: 'free',
    cost: 30250,
    size: '15 L',
    art: 'barrel',
    pack: '10 桶 / 组',
    rule: '桶水积分换购示例，配送以实际开通区域和商品说明为准。',
  },
  {
    id: 'water-trial',
    name: '澧沄清泉体验装',
    group: 'mixed',
    cost: 300,
    payment: 9.9,
    size: '330 mL',
    art: 'slim',
    pack: '6 瓶 / 组',
    rule: '可模拟积分加价兑换。金额只写入兑换记录，不发起付款。',
  },
];

// Shared by the shop and the water service, including a cold start from either tab.
export const waterCustomer = () => uni.getStorageSync(ACCOUNT_KEY)?.profile?.id || INITIAL.profile.id;

const INITIAL = {
  profile: {
    id: 'LYZP0108',
    nickname: '澧沄会员',
    phone: '',
    phoneVerifiedAt: '',
    avatar: '',
    personalized: true,
  },
  agreements: { terms: false, privacy: false },
  agreementHistory: [],
  phoneChallenge: null,
  addresses: [],
  sequence: 0,
  growth: 260,
  growthLedger: [
    { id: 'new-member', title: '会员体验成长值', delta: 260, at: '2026-12-08T00:00:00.000Z' },
  ],
  points: 1260,
  pointsLedger: [
    { id: 'welcome', title: '会员体验积分', delta: 1260, at: '2026-12-08T00:00:00.000Z' },
  ],
  balance: 0,
  balanceLedger: [],
  coupons: [
    {
      id: 'welcome-coupon',
      offerId: 'member-5',
      name: '5 元新客券',
      value: 5,
      status: 'unused',
      code: 'LY-START-0108',
      rule: WELCOME_COUPON_RULE,
    },
  ],
  redemptions: [],
  applications: [],
};

const clone = (value) => JSON.parse(JSON.stringify(value));
const clean = (value) => String(value || '').trim();

function displayCoupon(coupon) {
  if (coupon.id === 'welcome-coupon' && coupon.rule === '精选商品可用。此券码供本地交互演示。')
    return { ...coupon, rule: WELCOME_COUPON_RULE };
  if (coupon.offerId === 'member-5' && coupon.rule === '精选商品无门槛，领取后 30 天内可演示使用。')
    return { ...coupon, rule: MEMBER_COUPON_RULE };
  return coupon;
}

function requirePhone(value) {
  const phone = clean(value).replace(/\s/g, '');
  if (!/^1[3-9]\d{9}$/.test(phone)) throw new Error('请输入正确的手机号');
  return phone;
}

export function parseAddress(input) {
  const normalized = clean(input)
    .replace(/(?:收货人|姓名|手机号|联系电话|电话|详细地址|收货地址|地址)[：:]\s*/g, ' ')
    .replace(/[，,；;\s]+/g, ' ')
    .trim();
  const parts = normalized.match(/^([^\d]{2,30}?)\s*(1[3-9]\d{9})\s*(\D.{3,119})$/);
  if (!parts) throw new Error('未识别，请按姓名、手机号、详细地址的格式填写');
  const [, name, phone, detail] = parts;
  return { name: name.trim(), phone, detail: detail.trim() };
}

export function displayAddress(address) {
  const { province, city, district, detail, door } = address;
  const region = [province, city, district].filter(Boolean).join('');
  return (
    [region && detail.startsWith(region) ? '' : region, detail].join('') + (door ? ' ' + door : '')
  );
}

function addressSnapshot(address) {
  const { id, name, phone } = address;
  return { id, name, phone, detail: displayAddress(address) };
}

export function createAccountStore(storage, timestamp = () => new Date().toISOString()) {
  function read() {
    const saved = storage.getStorageSync(ACCOUNT_KEY);
    return clone(
      saved && typeof saved === 'object'
        ? {
            ...INITIAL,
            ...saved,
            profile: { ...INITIAL.profile, ...saved.profile },
            agreements: { ...INITIAL.agreements, ...saved.agreements },
          }
        : INITIAL,
    );
  }

  function commit(state) {
    storage.setStorageSync(ACCOUNT_KEY, state);
  }

  function readForDisplay() {
    const state = read();
    for (const entry of state.balanceLedger) {
      if (entry.title === '余额充值演示') entry.title = BALANCE_RECHARGE_TITLE;
    }
    for (const entry of state.growthLedger) {
      if (entry.title === '充值演示') entry.title = GROWTH_RECHARGE_TITLE;
    }
    state.coupons = state.coupons.map(displayCoupon);
    return state;
  }

  function updateId(state, prefix) {
    state.sequence += 1;
    return prefix + '-' + state.sequence.toString(36).toUpperCase().padStart(4, '0');
  }

  function saveProfile(fields) {
    const state = read();
    const nickname = clean(fields.nickname);
    if (nickname.length < 1 || nickname.length > 20) throw new Error('昵称须为 1–20 个字符');
    const phone = fields.phone == null ? state.profile.phone : clean(fields.phone);
    const validatedPhone = phone ? requirePhone(phone) : '';
    state.profile = {
      ...state.profile,
      nickname,
      phone: validatedPhone,
      phoneVerifiedAt: validatedPhone === state.profile.phone ? state.profile.phoneVerifiedAt : '',
      avatar: clean(fields.avatar),
      personalized: Boolean(fields.personalized),
    };
    commit(state);
    return state.profile;
  }

  function issueDemoPhoneCode(value) {
    const state = read();
    const phone = requirePhone(value);
    const code = '246810';
    state.phoneChallenge = { phone, code, validUntil: Date.parse(timestamp()) + 10 * 60 * 1000 };
    commit(state);
    return code;
  }

  function bindDemoPhone(value, code) {
    const phone = requirePhone(value);
    const state = read();
    const check = state.phoneChallenge;
    if (
      !check ||
      check.phone !== phone ||
      check.code !== clean(code) ||
      Date.parse(timestamp()) >= check.validUntil
    ) {
      throw new Error('验证码有误或已失效，请重新获取');
    }
    state.profile.phone = phone;
    state.profile.phoneVerifiedAt = timestamp();
    state.phoneChallenge = null;
    commit(state);
    return state.profile;
  }

  function setAgreement(key, accepted) {
    if (!['terms', 'privacy'].includes(key)) throw new Error('未识别协议类型');
    const state = read();
    const next = Boolean(accepted);
    if (state.agreements[key] !== next) {
      state.agreements[key] = next;
      state.agreementHistory.unshift({
        id: updateId(state, 'agreement'),
        key,
        accepted: next,
        at: timestamp(),
      });
      commit(state);
    }
    return state.agreements;
  }

  function selectAddress(id) {
    const address = read().addresses.find((entry) => entry.id === id);
    if (!address) throw new Error('收货地址已不存在');
    const snapshot = addressSnapshot(address);
    storage.setStorageSync(SELECTED_ADDRESS_KEY, snapshot);
    return snapshot;
  }

  function saveAddress(input) {
    const state = read();
    const name = clean(input.name);
    const detail = clean(input.detail);
    if (!name || !detail) throw new Error('请填写收货人和详细地址');
    const phone = requirePhone(input.phone);
    const existing = state.addresses.find((entry) => entry.id === input.id);
    const id = existing ? existing.id : updateId(state, 'addr');
    const isDefault =
      Boolean(input.isDefault) ||
      !state.addresses.some((entry) => entry.id !== id && entry.isDefault);
    const postalCode = clean(input.postalCode);
    if (postalCode && !/^\d{6}$/.test(postalCode)) throw new Error('邮政编码须为 6 位数字');
    const address = {
      id,
      name,
      phone,
      detail,
      isDefault,
      province: clean(input.province),
      city: clean(input.city),
      district: clean(input.district),
      door: clean(input.door),
      postalCode,
    };
    state.addresses = state.addresses
      .filter((entry) => entry.id !== id)
      .map((entry) => (isDefault ? { ...entry, isDefault: false } : entry));
    state.addresses.unshift(address);
    commit(state);
    if (storage.getStorageSync(SELECTED_ADDRESS_KEY)?.id === id) {
      storage.setStorageSync(SELECTED_ADDRESS_KEY, addressSnapshot(address));
    }
    return address;
  }

  function removeAddress(id) {
    const state = read();
    state.addresses = state.addresses.filter((entry) => entry.id !== id);
    if (state.addresses.length && !state.addresses.some((entry) => entry.isDefault)) {
      state.addresses[0].isDefault = true;
    }
    commit(state);
    if (storage.getStorageSync(SELECTED_ADDRESS_KEY)?.id === id)
      storage.removeStorageSync(SELECTED_ADDRESS_KEY);
  }

  function redeem(rewardId) {
    const state = read();
    const reward = REWARDS.find((entry) => entry.id === rewardId);
    if (!reward) throw new Error('该兑换已下架');
    if (state.redemptions.some((entry) => entry.rewardId === reward.id))
      throw new Error('已兑换，请查看兑换记录');
    if (state.points < reward.cost) throw new Error('可用积分不足');
    const at = timestamp();
    const id = updateId(state, 'LY');
    const record = {
      id,
      rewardId: reward.id,
      name: reward.name,
      cost: reward.cost,
      payment: reward.payment || 0,
      at,
    };
    if (reward.group === 'coupon') {
      record.code = id;
      state.coupons.unshift({
        id,
        name: reward.name,
        value: reward.value,
        status: 'unused',
        code: id,
        rule: reward.rule,
        expiresAt: new Date(Date.parse(at) + 30 * 86400000).toISOString(),
      });
    }
    state.points -= reward.cost;
    state.pointsLedger.unshift({ id, title: '兑换 ' + reward.name, delta: -reward.cost, at });
    state.redemptions.unshift(record);
    commit(state);
    return record;
  }

  function claimMemberOffer(offerId) {
    const state = read();
    const offer = MEMBER_OFFERS.find(({ id }) => id === offerId);
    if (!offer) throw new Error('该权益已下架');
    if (state.coupons.some((item) => item.offerId === offer.id)) throw new Error('优惠券已领取');
    const id = updateId(state, 'LY');
    const coupon = {
      ...offer,
      offerId: offer.id,
      id,
      status: 'unused',
      code: id,
      expiresAt: new Date(Date.parse(timestamp()) + 30 * 86400000).toISOString(),
    };
    state.coupons.unshift(coupon);
    commit(state);
    return coupon;
  }

  function useDemoCoupon(id) {
    const state = read();
    const coupon = state.coupons.find((item) => item.id === id);
    if (!coupon || couponStatus(coupon, timestamp()) !== 'unused')
      throw new Error('该优惠券当前不可使用');
    coupon.status = 'used';
    coupon.usedAt = timestamp();
    commit(state);
    return displayCoupon(coupon);
  }

  function demoRecharge(value) {
    const amount = Number(value);
    if (!Number.isFinite(amount) || amount < 1 || amount > 5000)
      throw new Error('请输入 1–5000 元的模拟金额');
    const cents = Math.round(amount * 100);
    const state = read();
    state.balance += cents;
    const id = updateId(state, 'recharge');
    const at = timestamp();
    state.balanceLedger.unshift({ id, title: BALANCE_RECHARGE_TITLE, amount: cents, at });
    const growthGain = Math.floor(cents / 100);
    state.growth += growthGain;
    state.growthLedger.unshift({ id, title: GROWTH_RECHARGE_TITLE, delta: growthGain, at });
    commit(state);
    return state.balance;
  }

  function applyForPromotion(input) {
    const state = read();
    const name = clean(input.name);
    if (name.length < 2 || name.length > 20 || /\d/.test(name))
      throw new Error('请输入 2–20 个字符的姓名');
    const phone = requirePhone(input.phone);
    if (!input.accepted) throw new Error('请先阅读并同意申请说明');
    const role = input.role === 'leader' ? 'leader' : 'referrer';
    if (state.applications.some((entry) => entry.role === role))
      throw new Error('申请已提交，可在本页查看');
    const record = {
      id: updateId(state, 'apply'),
      role,
      name,
      phone,
      status: 'pending',
      at: timestamp(),
    };
    state.applications.unshift(record);
    commit(state);
    return record;
  }

  return {
    read: readForDisplay,
    saveProfile,
    issueDemoPhoneCode,
    bindDemoPhone,
    setAgreement,
    saveAddress,
    selectAddress,
    removeAddress,
    redeem,
    claimMemberOffer,
    useDemoCoupon,
    demoRecharge,
    applyForPromotion,
  };
}

export function couponStatus(coupon, at = new Date().toISOString()) {
  return coupon.status === 'unused' && coupon.expiresAt && coupon.expiresAt <= at
    ? 'expired'
    : coupon.status;
}

// Code 39 symbol widths (standard data, verified against ZXing's alphabet table).
const CODE39 = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-. $/+%';
const WIDTHS = [
  0x034, 0x121, 0x061, 0x160, 0x031, 0x130, 0x070, 0x025, 0x124, 0x064, 0x109, 0x049, 0x148, 0x019,
  0x118, 0x058, 0x00d, 0x10c, 0x04c, 0x01c, 0x103, 0x043, 0x142, 0x013, 0x112, 0x052, 0x007, 0x106,
  0x046, 0x016, 0x181, 0x0c1, 0x1c0, 0x091, 0x190, 0x0d0, 0x085, 0x184, 0x0c4, 0x0a8, 0x0a2, 0x08a,
  0x02a,
];

export function code39Bars(value) {
  const chars = [...clean(value).toUpperCase()];
  if (!chars.length || chars.length > 24 || chars.some((char) => !CODE39.includes(char))) return [];
  const symbols = [0x094, ...chars.map((char) => WIDTHS[CODE39.indexOf(char)]), 0x094];
  const encoded = symbols.flatMap((symbol, symbolIndex) => {
    const widths = Array.from({ length: 9 }, (_, index) => ({
      black: index % 2 === 0,
      width: symbol & (1 << (8 - index)) ? 2 : 1,
    }));
    return symbolIndex === symbols.length - 1 ? widths : [...widths, { black: false, width: 1 }];
  });
  return [{ black: false, width: 10 }, ...encoded, { black: false, width: 10 }];
}
