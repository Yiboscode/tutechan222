export const businessModes = [
  {
    id: 'supply',
    name: '进货价供货',
    freightBy: 'platform',
    serviceBps: 0,
    detail: '平台审核进货价并按核定供货价结算，正向快递费由平台承担。',
  },
  {
    id: 'service',
    name: '平台服务',
    freightBy: 'merchant',
    serviceBps: 2000,
    detail: '按消费者实付商品金额计提 20% 服务费，运费和平台券不计入基数，正向快递费由商家承担。',
  },
];

export const depositModes = [
  {
    id: 'withhold',
    name: '按货款扣留',
    detail: '按每期应付货款的 20% 扣留，累计至 ¥20,000 停止。',
  },
  {
    id: 'once',
    name: '一次性缴纳',
    detail: '登记 ¥20,000 的模拟缴纳凭证，审批通过后停止逐笔扣留。',
  },
  {
    id: 'waive',
    name: '申请免缴',
    detail: '提交免缴理由、适用范围、期限和独立担保凭证。平台书面模拟审批前仍沿用当前方式。',
  },
];

export const licenseTypes = [
  { id: 'license', name: '营业执照' },
  { id: 'food', name: '食品经营或生产许可' },
  { id: 'brand', name: '品牌授权' },
  { id: 'report', name: '商品质检报告' },
];
export const signatureMethods = [
  { id: 'customer', name: '消费者确认收货' },
  { id: 'courier', name: '物流系统签收' },
  { id: 'photo', name: '骑手或快递员拍照回单' },
  { id: 'locker', name: '驿站或快递柜取件' },
];
export const businessStatuses = {
  pending: '待审核',
  approved: '已通过',
  rejected: '已驳回',
  failed: '不合格待整改',
  passed: '抽检合格',
  expired: '已过期',
  scheduled: '待模拟记账',
  frozen: '争议冻结',
  partially_posted: '部分已模拟记账',
  posted: '已模拟记账',
  open: '待平台复核',
  release: '复核放行',
  deduct: '复核扣减',
};
export const depositCap = 2_000_000;
export const defaultBusinessCalendar = { rest: ['2027-01-01'], working: [] };

const STORAGE_KEY = 'liyun:merchant-business-v1';
const day = 86_400_000;
const clean = (value) => String(value ?? '').trim();
const copy = (value) => JSON.parse(JSON.stringify(value));
const match = (items, id) => items.find((item) => item.id === id);
const deductPercent = (value, bps) =>
  Math.floor(value / 10000) * bps + Math.floor(((value % 10000) * bps) / 10000);
const productKey = (value) => clean(value).normalize('NFKC').replace(/\s+/g, '').toLowerCase();
export const businessToday = (now = Date.now()) =>
  new Date(now + 8 * 60 * 60 * 1000).toISOString().slice(0, 10);
export const businessMoney = (cents) => '¥' + (cents / 100).toFixed(2);

function requireThat(condition, message) {
  if (!condition) throw new Error(message);
}

function dateTime(date) {
  const text = clean(date);
  const epoch = Date.parse(text + 'T00:00:00.000Z');
  requireThat(
    /^\d{4}-\d{2}-\d{2}$/.test(text) &&
      Number.isFinite(epoch) &&
      new Date(epoch).toISOString().startsWith(text),
    '请填写有效日期',
  );
  return epoch;
}

export function workingDateAfter(date, count = 1, calendar = defaultBusinessCalendar) {
  let cursor = dateTime(date);
  requireThat(Number.isInteger(count) && count >= 1 && count <= 100, '工作日计算天数无效');
  while (count > 0) {
    cursor += day;
    const next = new Date(cursor);
    const key = next.toISOString().slice(0, 10);
    const weekDay = next.getUTCDay();
    if (
      calendar.working.includes(key) ||
      (!calendar.rest.includes(key) && weekDay > 0 && weekDay < 6)
    )
      count -= 1;
  }
  return new Date(cursor).toISOString().slice(0, 10);
}

function wantText(value, label, maximum = 120) {
  const text = clean(value);
  requireThat(text && text.length <= maximum, '请填写有效' + label);
  return text;
}

function money(value, label, maximum = 1_000_000_000) {
  const cents = Number(value ?? 0);
  requireThat(Number.isSafeInteger(cents) && cents >= 0 && cents <= maximum, label + '金额无效');
  return cents;
}

function signedDate(value) {
  const text = clean(value);
  requireThat(/^\d{4}-\d{2}-\d{2}T(?:[01]\d|2[0-3]):[0-5]\d$/.test(text), '请填写首次有效签收时间');
  const key = text.slice(0, 10);
  dateTime(key);
  return key;
}

function initialState() {
  return {
    sequence: 0,
    profile: { name: '', contact: '', phone: '', category: '' },
    contracts: [],
    licenses: [],
    inspections: [],
    bills: [],
    disputes: [],
    deposit: {
      mode: 'withhold',
      balance: 0,
      expiry: '',
      scope: '',
      applicationId: '',
      requests: [],
      ledger: [],
    },
  };
}

function newId(state, prefix) {
  state.sequence += 1;
  return prefix + '-' + String(state.sequence).padStart(4, '0');
}

function draftReview(items, id) {
  const item = match(items, id);
  requireThat(item?.status === 'pending', '仅待审核记录可处理');
  return item;
}

function activeContract(state, contractId) {
  const item = match(state.contracts, contractId);
  requireThat(item?.status === 'approved', '请选择已审核通过的商品合同');
  return item;
}

function depositModeFor(deposit, product, date) {
  if (deposit.mode !== 'waive') return deposit.mode;
  const scope = deposit.scope.split(/[,，、]/).map(productKey);
  const applies = scope.includes(productKey(product)) || scope.includes('全部已审商品');
  return applies && date >= deposit.effectiveDate && date <= deposit.expiry ? 'waive' : 'withhold';
}

function updateBillState(bill, disputes) {
  const entries = disputes.filter((entry) => entry.billId === bill.id);
  bill.frozen = entries
    .filter((entry) => entry.status === 'open')
    .reduce((sum, item) => sum + item.amount, 0);
  bill.disputeDeduction = entries
    .filter((entry) => entry.status === 'deduct')
    .reduce((sum, item) => sum + item.amount, 0);
  const due = bill.net - bill.disputeDeduction;
  bill.available = Math.max(0, due - bill.frozen - bill.posted);
  bill.status = bill.frozen
    ? bill.posted
      ? 'partially_posted'
      : 'frozen'
    : bill.posted >= due && bill.postedAt
    ? 'posted'
    : 'scheduled';
}

export function createMerchantBusiness(
  storage,
  clock = Date.now,
  calendar = defaultBusinessCalendar,
) {
  const read = () => copy(storage.getStorageSync(STORAGE_KEY) || initialState());
  function transact(operation) {
    const state = read();
    const result = operation(state);
    storage.setStorageSync(STORAGE_KEY, state);
    return result;
  }
  const today = () => businessToday(clock());

  return {
    read,
    saveProfile(input) {
      const name = wantText(input.name, '商家名称', 60);
      const contact = wantText(input.contact, '联系人', 30);
      const phone = clean(input.phone);
      requireThat(/^1[3-9]\d{9}$/.test(phone), '请填写 11 位模拟手机号');
      const category = clean(input.category).slice(0, 60);
      return transact((state) => {
        state.profile = { name, contact, phone, category, updatedAt: clock() };
        return state.profile;
      });
    },
    submitContract(input) {
      const mode = match(businessModes, input.mode);
      requireThat(mode, '请选择合同合作模式');
      const product = wantText(input.product, '商品与规格', 70);
      const evidence = wantText(input.evidence, mode.id === 'supply' ? '进货凭证' : '合作确认凭证');
      const unitCost = mode.id === 'supply' ? money(input.unitCost, '供货单价') : 0;
      requireThat(mode.id !== 'supply' || unitCost > 0, '请填写大于零的供货单价');
      return transact((state) => {
        requireThat(
          !state.contracts.some(
            (item) =>
              productKey(item.product) === productKey(product) &&
              ['pending', 'approved'].includes(item.status),
          ),
          '该商品已有待审核或生效合同，同一商品限一种模式',
        );
        const item = {
          id: newId(state, 'HT'),
          mode: mode.id,
          product,
          evidence,
          unitCost,
          freightBy: mode.freightBy,
          serviceBps: mode.serviceBps,
          status: 'pending',
          submittedAt: clock(),
        };
        state.contracts.unshift(item);
        return item;
      });
    },
    reviewContract(id, approved, note = '') {
      return transact((state) => {
        const item = draftReview(state.contracts, id);
        item.status = approved ? 'approved' : 'rejected';
        item.note = approved ? clean(note) : wantText(note, '驳回依据');
        return item;
      });
    },
    submitLicense(input) {
      const kind = match(licenseTypes, input.type);
      requireThat(kind, '请选择证照类型');
      const number = wantText(input.number, '证照或报告编号', 60);
      const expiry = clean(input.expiry);
      dateTime(expiry);
      requireThat(expiry >= today(), '所提交证照已过有效期');
      return transact((state) => {
        requireThat(
          !state.licenses.some(
            (item) => item.type === kind.id && item.number === number && item.status === 'pending',
          ),
          '该证照已提交，请等待核验',
        );
        const item = {
          id: newId(state, 'ZZ'),
          type: kind.id,
          number,
          expiry,
          status: 'pending',
          submittedAt: clock(),
        };
        state.licenses.unshift(item);
        return item;
      });
    },
    reviewLicense(id, approved, note = '') {
      return transact((state) => {
        const item = draftReview(state.licenses, id);
        requireThat(!approved || item.expiry >= today(), '证照已过有效期');
        item.status = approved ? 'approved' : 'rejected';
        item.note = approved ? clean(note) : wantText(note, '驳回依据');
        return item;
      });
    },
    submitInspection(input) {
      const lot = wantText(input.lot, '生产批次', 60);
      const report = wantText(input.report, '抽检凭证或报告编号');
      const sampleDate = clean(input.sampleDate);
      dateTime(sampleDate);
      return transact((state) => {
        const contract = activeContract(state, input.contractId);
        requireThat(
          !state.inspections.some((item) => item.contractId === contract.id && item.lot === lot),
          '该商品批次已有抽检记录',
        );
        const item = {
          id: newId(state, 'QC'),
          contractId: contract.id,
          product: contract.product,
          lot,
          sampleDate,
          report,
          status: 'pending',
        };
        state.inspections.unshift(item);
        return item;
      });
    },
    reviewInspection(id, approved, note = '') {
      return transact((state) => {
        const item = draftReview(state.inspections, id);
        item.status = approved ? 'passed' : 'failed';
        item.note = approved ? clean(note) : wantText(note, '不合格原因及整改要求');
        return item;
      });
    },
    requestDeposit(input) {
      const mode = match(depositModes, input.mode);
      requireThat(mode, '请选择保证金方式');
      const evidence =
        mode.id === 'withhold'
          ? ''
          : wantText(input.evidence, mode.id === 'once' ? '一次性缴纳模拟凭证' : '独立担保凭证');
      const reason = mode.id === 'waive' ? wantText(input.reason, '免缴理由', 200) : '';
      const scope = mode.id === 'waive' ? wantText(input.scope, '免缴适用范围') : '';
      const expiry = mode.id === 'waive' ? clean(input.expiry) : '';
      if (expiry) {
        const until = dateTime(expiry);
        const deadline = new Date(dateTime(today()));
        deadline.setUTCFullYear(deadline.getUTCFullYear() + 1);
        requireThat(expiry > today() && until <= deadline.getTime(), '免缴期限须在未来十二个月内');
      }
      requireThat(mode.id !== 'waive' || expiry, '请填写免缴期限');
      return transact((state) => {
        requireThat(
          !state.deposit.requests.some((item) => item.status === 'pending'),
          '已有待审批的保证金申请',
        );
        requireThat(
          !state.deposit.balance || mode.id === state.deposit.mode,
          '当前仍有保证金余额，请先完成现有方式的结清',
        );
        const item = {
          id: newId(state, 'BZ'),
          mode: mode.id,
          reason,
          scope,
          expiry,
          evidence,
          status: 'pending',
          submittedAt: clock(),
        };
        state.deposit.requests.unshift(item);
        return item;
      });
    },
    reviewDeposit(id, approved, note = '') {
      return transact((state) => {
        const deposit = state.deposit;
        const item = draftReview(deposit.requests, id);
        item.status = approved ? 'approved' : 'rejected';
        item.note = approved ? clean(note) : wantText(note, '驳回依据');
        if (approved) {
          requireThat(
            !deposit.balance || item.mode === deposit.mode,
            '已有保证金余额，暂不能切换方式',
          );
          requireThat(item.mode !== 'waive' || item.expiry > today(), '免缴期限已到期，请重新申请');
          Object.assign(deposit, {
            mode: item.mode,
            expiry: item.expiry,
            scope: item.scope,
            effectiveDate: today(),
            applicationId: item.id,
          });
          if (item.mode === 'once' && deposit.balance !== depositCap) {
            const amount = depositCap - deposit.balance;
            deposit.ledger.unshift({
              id: item.id,
              amount,
              description: '一次性缴纳凭证模拟确认',
              at: clock(),
            });
            deposit.balance = depositCap;
          }
        }
        return item;
      });
    },
    createBill(input) {
      const number = wantText(input.number, '订单编号', 50);
      const channel = match(signatureMethods, input.signedBy);
      return transact((state) => {
        const previous = state.bills.find((item) => item.number === number);
        if (previous) {
          requireThat(previous.contractId === input.contractId, '该订单号与现有合同不一致');
          return previous;
        }
        const contract = activeContract(state, input.contractId);
        requireThat(channel, '请提交有效签收凭证类型');
        const signedAt = clean(input.signedAt);
        const tDay = signedDate(signedAt);
        const dueDate = workingDateAfter(tDay, 1, calendar);
        const receivedDate = dueDate;
        const quantity = Number(input.qty);
        requireThat(
          Number.isInteger(quantity) && quantity > 0 && quantity <= 100000,
          '请填写有效签收数量',
        );
        const itemPaid = money(input.itemPaid, '商品实付');
        const refunds = money(input.refunds, '商品退款', itemPaid);
        const freight = money(input.freight, '运费');
        const platformCoupon = money(input.platformCoupon, '平台券');
        const deductions = money(input.deductions, '其他扣减');
        const serviceBase = contract.mode === 'service' ? itemPaid - refunds : 0;
        const fee = deductPercent(serviceBase, contract.serviceBps);
        const gross =
          contract.mode === 'supply' ? contract.unitCost * quantity : serviceBase + platformCoupon;
        const merchantBeforeDeposit = Math.max(0, gross - fee - deductions);
        const mode = depositModeFor(state.deposit, contract.product, dueDate);
        const withheld =
          mode === 'withhold'
            ? Math.min(
                depositCap - state.deposit.balance,
                deductPercent(merchantBeforeDeposit, 2000),
              )
            : 0;
        const net = merchantBeforeDeposit - withheld;
        const record = {
          id: newId(state, 'DZ'),
          contractId: contract.id,
          number,
          signedAt,
          signedBy: channel.id,
          tDay,
          dueDate,
          receivedDate,
          quantity,
          product: contract.product,
          mode: contract.mode,
          unitCost: contract.unitCost,
          serviceBps: contract.serviceBps,
          freightBy: contract.freightBy,
          itemPaid,
          refunds,
          freight,
          platformCoupon,
          deductions,
          serviceBase,
          fee,
          gross,
          merchantBeforeDeposit,
          withheld,
          net,
          depositMode: mode,
          posted: 0,
          postedAt: '',
          confirmedAt: '',
          frozen: 0,
          disputeDeduction: 0,
          available: net,
          status: 'scheduled',
        };
        if (withheld > 0) {
          state.deposit.balance += withheld;
          state.deposit.ledger.unshift({
            id: record.id,
            amount: withheld,
            description: '分账账单保证金计提',
            at: clock(),
          });
        }
        state.bills.unshift(record);
        return record;
      });
    },
    confirmBill(id, date = today()) {
      dateTime(date);
      return transact((state) => {
        const bill = match(state.bills, id);
        requireThat(bill, '未找到对账单');
        requireThat(date >= bill.receivedDate, '请在账单送达后核对');
        bill.confirmedAt ||= date;
        return bill;
      });
    },
    postBill(id, date = today()) {
      dateTime(date);
      return transact((state) => {
        const bill = match(state.bills, id);
        requireThat(bill, '未找到结算账单');
        requireThat(date >= bill.dueDate, '尚未到达 T+1 记账日');
        if (bill.postedAt && bill.available === 0) return bill;
        bill.posted += bill.available;
        bill.postedAt = date;
        updateBillState(bill, state.disputes);
        return bill;
      });
    },
    raiseDispute(billId, input) {
      const reason = wantText(input.reason, '争议原因', 200);
      const evidence = wantText(input.evidence, '争议凭证');
      const date = clean(input.date) || today();
      dateTime(date);
      return transact((state) => {
        const bill = match(state.bills, billId);
        requireThat(bill, '未找到对账单');
        const deadline = workingDateAfter(bill.receivedDate, 3, calendar);
        requireThat(
          date >= bill.receivedDate && date <= deadline,
          '请在收到对账单后三个工作日内提交争议',
        );
        const amount = money(input.amount, '争议', bill.available);
        requireThat(amount > 0, '请输入未模拟记账范围内的争议金额');
        const item = {
          id: newId(state, 'ZY'),
          billId,
          number: bill.number,
          reason,
          evidence,
          date,
          amount,
          status: 'open',
        };
        state.disputes.unshift(item);
        updateBillState(bill, state.disputes);
        return item;
      });
    },
    resolveDispute(id, decision, note) {
      const result = wantText(note, '复核依据', 200);
      requireThat(['release', 'deduct'].includes(decision), '请选择有效处理结果');
      return transact((state) => {
        const item = match(state.disputes, id);
        requireThat(item?.status === 'open', '争议已处理或不存在');
        item.status = decision;
        item.note = result;
        updateBillState(match(state.bills, item.billId), state.disputes);
        return item;
      });
    },
  };
}

const memory = new Map();
export const merchantBusiness = createMerchantBusiness({
  getStorageSync: (key) => (typeof uni === 'undefined' ? memory.get(key) : uni.getStorageSync(key)),
  setStorageSync: (key, value) => {
    if (typeof uni === 'undefined') memory.set(key, value);
    else uni.setStorageSync(key, value);
  },
});
