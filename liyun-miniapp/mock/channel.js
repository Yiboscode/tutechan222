export const CHANNEL_KEY = 'liyun:channel-v1';
export const PROMOTION_CODE = 'LY-LOCAL15';
export const CHANNEL_ROLES = ['业务员', '业务经理', '企业合伙人', '城市总'];
const RATES = [600, 450, 300, 150];
const SAMPLE_AGENT = '模拟城市代理';
const SAMPLE_MEMBER = '模拟业务员';

const SAMPLE = {
  sequence: 0,
  promotionActive: true,
  grants: [
    {
      id: 'city-demo',
      city: '张家界市',
      agent: SAMPLE_AGENT,
      startsOn: '2026-12-08',
      endsOn: '2029-12-07',
      active: true,
      strict: false,
    },
  ],
  members: [
    {
      id: 'member-demo',
      grantId: 'city-demo',
      name: SAMPLE_MEMBER,
      role: '业务员',
      district: '永定区',
      joinedOn: '2026-12-08',
      reportedOn: '2026-12-08',
      reported: true,
    },
  ],
  allocations: [],
  assessment: {
    tier: 0,
    strict: false,
    achieved: 5,
    previous: 62,
    current: 59,
    channelPrevious: 68,
    channelCurrent: 72,
    retentionLine: 65,
  },
};

const tidy = (value) => String(value ?? '').trim();
const dateOnly = (value) => tidy(value).slice(0, 10);

function parseDate(value) {
  const day = dateOnly(value);
  const instant = Date.parse(day + 'T00:00:00Z');
  if (
    !/^\d{4}-\d{2}-\d{2}$/.test(day) ||
    Number.isNaN(instant) ||
    new Date(instant).toISOString().slice(0, 10) !== day
  ) {
    throw new Error('请选择有效日期');
  }
  return day;
}

export function isGrantEffective(grant, today = dateOnly(new Date().toISOString())) {
  return Boolean(grant.active && grant.startsOn <= today && grant.endsOn >= today);
}

export function isReportEffective(member, today) {
  return Boolean(member?.reported && member.reportedOn && member.reportedOn <= today);
}

export function memberReportingLabel(member, today) {
  if (!member.reported || !member.reportedOn) return '未报备';
  if (today && !isReportEffective(member, today)) return '待生效';
  const start = new Date(member.joinedOn + 'T00:00:00Z');
  const end = Date.parse(member.reportedOn + 'T00:00:00Z');
  let days = 0;
  while (start.getTime() < end && days <= 5) {
    start.setUTCDate(start.getUTCDate() + 1);
    if (start.getUTCDay() !== 0 && start.getUTCDay() !== 6) days += 1;
  }
  return days > 5 ? '已报备 · 超过 5 工作日' : '已报备';
}

function centsFor(value) {
  const amount = tidy(value);
  if (!/^\d{1,8}(\.\d{1,2})?$/.test(amount)) throw new Error('请输入有效成交额，最多两位小数');
  const [whole, decimals = ''] = amount.split('.');
  return Number(whole) * 100 + Number(decimals.padEnd(2, '0'));
}

export function calculateAllocation(input) {
  const base = centsFor(input.amount);
  const gmv = input.signed ? base : 0;
  const fee = Math.floor((gmv * 2000) / 10000);
  let group = 'platform';

  if (!input.signed) group = 'pending';
  else if (input.eligibleMember && input.protectedRepeat) group = 'business';
  else if (input.newCustomer && input.validCode) group = 'promotion';
  else if (input.eligibleMember) group = 'business';

  const shares = CHANNEL_ROLES.map((role, index) => ({
    role,
    rate: RATES[index] / 100,
    amount:
      group === 'business' && input.levels?.[index] !== false
        ? Math.floor((gmv * RATES[index]) / 10000)
        : 0,
  }));
  const promotion = group === 'promotion' ? Math.floor((gmv * 1500) / 10000) : 0;
  const platform = fee - promotion - shares.reduce((sum, item) => sum + item.amount, 0);

  return { base, gmv, fee, group, shares, promotion, platform };
}

export function evaluateChannel(form) {
  const tier = Number(form.tier);
  const achieved = Number(form.achieved);
  const previous = Number(form.previous);
  const current = Number(form.current);
  const channelPrevious = Number(form.channelPrevious ?? form.previous);
  const channelCurrent = Number(form.channelCurrent ?? form.current);
  const line = Number(form.retentionLine);
  const limit = [10, form.strict ? 10 : 5, form.strict ? 10 : 3][tier];
  if (
    !limit ||
    tidy(form.achieved) === '' ||
    tidy(form.previous) === '' ||
    tidy(form.current) === '' ||
    tidy(form.channelPrevious ?? form.previous) === '' ||
    tidy(form.channelCurrent ?? form.current) === '' ||
    tidy(form.retentionLine) === '' ||
    !Number.isInteger(achieved) ||
    achieved < 0 ||
    !Number.isFinite(previous) ||
    !Number.isFinite(current) ||
    !Number.isFinite(line) ||
    !Number.isFinite(channelPrevious) ||
    !Number.isFinite(channelCurrent) ||
    channelPrevious < 0 ||
    channelCurrent < 0 ||
    previous < 0 ||
    current < 0 ||
    line < 0 ||
    line > 100
  ) {
    throw new Error('请填写有效晋升人数、达成率与保级线');
  }
  return {
    limit,
    qualified: achieved >= limit,
    rectify: previous < 60 && current < 60,
    downgrade: channelPrevious < line && channelCurrent < line,
  };
}

function displayGrant(grant) {
  if (grant.id === 'city-demo' && grant.agent === '演示城市代理')
    return { ...grant, agent: SAMPLE_AGENT };
  return grant;
}

function displayMember(member) {
  if (member.id === 'member-demo' && member.name === '演示业务员')
    return { ...member, name: SAMPLE_MEMBER };
  return member;
}

export function createChannelStore(storage, timestamp = () => new Date().toISOString()) {
  function read() {
    const stored = storage.getStorageSync(CHANNEL_KEY);
    return JSON.parse(
      JSON.stringify(
        stored
          ? { ...SAMPLE, ...stored, assessment: { ...SAMPLE.assessment, ...stored.assessment } }
          : SAMPLE,
      ),
    );
  }

  function save(state) {
    storage.setStorageSync(CHANNEL_KEY, state);
  }

  function readForDisplay() {
    const state = read();
    return {
      ...state,
      grants: state.grants.map(displayGrant),
      members: state.members.map(displayMember),
    };
  }

  function idFor(state, prefix) {
    state.sequence += 1;
    return prefix + '-' + state.sequence.toString(36).toUpperCase().padStart(4, '0');
  }

  function assertNoOverlap(state, grant) {
    if (
      grant.active &&
      state.grants.some(
        (item) =>
          item.id !== grant.id &&
          item.city.replace(/[\s市]+$/g, '') === grant.city.replace(/[\s市]+$/g, '') &&
          item.active &&
          item.startsOn <= grant.endsOn &&
          item.endsOn >= grant.startsOn,
      )
    ) {
      throw new Error('同一地级市已有重叠的有效城市授权');
    }
  }

  function saveGrant(input) {
    const state = read();
    const city = tidy(input.city);
    const agent = tidy(input.agent);
    const startsOn = parseDate(input.startsOn);
    const endsOn = parseDate(input.endsOn);
    if (!city || !agent || endsOn <= startsOn) throw new Error('请填写城市、代理方与有效授权期限');
    const existing = state.grants.find(({ id }) => id === input.id);
    const grant = {
      id: existing?.id || idFor(state, 'city'),
      city,
      agent,
      startsOn,
      endsOn,
      active: Boolean(input.active),
      strict: Boolean(input.strict),
    };
    assertNoOverlap(state, grant);
    state.grants = [grant, ...state.grants.filter((item) => item.id !== grant.id)];
    save(state);
    return displayGrant(grant);
  }

  function setGrantActive(id, active) {
    const existing = read().grants.find((grant) => grant.id === id);
    if (!existing) throw new Error('未找到城市授权');
    return saveGrant({ ...existing, active });
  }

  function saveMember(input) {
    const state = read();
    const name = tidy(input.name);
    const district = tidy(input.district);
    if (
      !name ||
      !district ||
      !state.grants.some(({ id }) => id === input.grantId) ||
      !CHANNEL_ROLES.includes(input.role)
    ) {
      throw new Error('请填写成员、区县、有效的城市记录和层级');
    }
    const existing = state.members.find(({ id }) => id === input.id);
    const joinedOn = parseDate(input.joinedOn);
    const reportedOn = input.reported
      ? parseDate(input.reportedOn || existing?.reportedOn || dateOnly(timestamp()))
      : '';
    if (reportedOn && reportedOn < joinedOn) throw new Error('报备日不能早于签约日');
    const member = {
      id: existing?.id || idFor(state, 'member'),
      grantId: input.grantId,
      role: input.role,
      name,
      district,
      joinedOn,
      reportedOn,
      reported: Boolean(input.reported),
    };
    state.members = [member, ...state.members.filter((item) => item.id !== member.id)];
    save(state);
    return displayMember(member);
  }

  function setPromotionActive(promotionActive) {
    const state = read();
    state.promotionActive = Boolean(promotionActive);
    save(state);
    return state.promotionActive;
  }

  function saveAllocation(input) {
    const state = read();
    const result = calculateAllocation({
      ...input,
      validCode: state.promotionActive && input.validCode,
    });
    const record = {
      ...result,
      refCode: tidy(input.refCode),
      memberId: tidy(input.memberId),
      id: idFor(state, 'order'),
      createdAt: timestamp(),
    };
    state.allocations = [record, ...state.allocations];
    save(state);
    return record;
  }

  function saveAssessment(input) {
    const state = read();
    evaluateChannel(input);
    state.assessment = { ...input };
    save(state);
    return state.assessment;
  }

  return {
    read: readForDisplay,
    saveGrant,
    setGrantActive,
    saveMember,
    setPromotionActive,
    saveAllocation,
    saveAssessment,
  };
}
