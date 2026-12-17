export const dutyLabels = {
  employee: '员工',
  manager: '部门主管',
  hr: '人事主管',
  finance: '财务复核员',
  city_lead: '城市负责人',
  observer: '业务查阅员',
  buyer: '采购负责人',
  legal: '法务专员',
  risk: '风控负责人',
  budget: '预算负责人',
  dispatcher: '配送调度',
  warehouse: '仓管员',
  channel: '渠道人员',
};
export const stages = {
  manager: '部门审批',
  hr: '人事复核',
  finance: '财务复核',
  buyer: '采购审核',
  legal: '法务复核',
  risk: '风控复核',
  budget: '预算确认',
  revision: '待补件',
  applicant: '申请人',
};
export const actions = {
  submit: '发起申请',
  resubmit: '补件重提',
  approve: '同意',
  reject: '驳回',
  return: '退回补件',
  withdraw: '撤回',
};
export const roles = {
  user: '会员',
  rider: '配送员',
  admin: '平台管理员',
  store: '门店',
  merchant: '商家',
};
export const deliveryLabels = {
  pool: '待接单',
  accepted: '待装车',
  loaded: '待出发',
  departed: '配送中',
  checked: '待签收',
  signed: '已送达',
};
export const pages = {
  rider: ['骑手配送', 'delivery', 'paperplane', '待接单、到户签到、签收和回桶'],
  counter: ['水票核销', 'counter', 'scan', '扫码核对纸票和电子水票'],
  station: ['调度仓储', 'delivery?station=1', 'map', '派单、清点装车和异常处理'],
  approval: ['移动审批', 'approval', 'checkbox', '待我审批、已办和我的申请'],
  apply: ['发起申请', 'apply', 'compose', '请假、报销、采购等七类申请'],
  store: ['门店履约', 'orders?kind=store', 'shop', '核对已付款订单并交接配送'],
  merchant: ['商家经营', 'orders?kind=merchant', 'cart', '处理商家订单与发货'],
  channel: ['城市与渠道', 'orders?kind=channel', 'staff', '推广业绩和团队信息'],
  route: ['配送路线', 'route', 'location', '安排送达顺序，打开地图或联系客户'],
  board: ['部门概览', 'board', 'bars', '本月申请概况与办理进度'],
  manage: ['岗位与预算', 'manage', 'gear', '分配内部岗位，设置部门月度预算'],
};
export const access = (me, job) => {
  if (!me) return false;
  const has = (duty) => me.duties?.includes(duty);
  switch (job) {
    case 'customer':
      return me.online === true && me.role === 'user';
    case 'profile':
      return Object.prototype.hasOwnProperty.call(roles, me.role);
    case 'board':
      return !!(has('observer') || has('city_lead'));
    case 'route':
    case 'rider':
      return me.role === 'rider';
    case 'counter':
      return ['store', 'rider'].includes(me.role);
    case 'station':
      return has('warehouse') || has('dispatcher');
    case 'apply':
    case 'approval':
      return !!me.duties?.some(
        (d) => d !== 'observer' && Object.prototype.hasOwnProperty.call(dutyLabels, d),
      );
    case 'merchant':
    case 'store':
      return me.role === job;
    case 'manage':
      return me.role === 'admin';
    case 'channel':
      return !!me.channel;
    default:
      return false;
  }
};
export const holdsStage = (me, stage) =>
  !!me?.duties?.some(
    (key) =>
      (key === 'city_lead' ? 'manager' : key) === stage &&
      Object.prototype.hasOwnProperty.call(stages, stage),
  );
export const reviewer = (me) =>
  ['manager', 'hr', 'finance', 'buyer', 'legal', 'risk', 'budget'].some((stage) =>
    holdsStage(me, stage),
  );
export const stationFilters = { 全部: 'all', 待派单: 'pool', 待装车: 'accepted', 异常: 'paused' };
// Keep destinations fixed in the app. A counter from the server cannot add a role or a URL.
export function queueLinks(person, counts = {}) {
  const result = [];
  const add = (key, label, to) => {
    const count = counts[key];
    if (Number.isSafeInteger(count) && count > 0) result.push({ key, label, count, to });
  };
  if (access(person, 'rider')) {
    add('mine', '配送中', 'delivery?tab=mine');
    add('pool', '待接单', 'delivery?tab=pool');
  }
  if (person?.duties?.includes('dispatcher')) {
    add('paused', '配送异常', 'delivery?station=1&filter=paused');
    add('assign', '待派单', 'delivery?station=1&filter=pool');
  }
  if (person?.duties?.includes('warehouse'))
    add('load', '待装车', 'delivery?station=1&filter=accepted');
  if (reviewer(person)) add('pending', '待我审批', 'approval?tab=pending');
  if (access(person, 'approval')) add('revision', '待补件', 'approval?tab=revision');
  return result;
}
export const money = (value) => '¥' + (Number(value || 0) / 100).toFixed(2);
export const pad = (value) => String(value).padStart(2, '0');
export function dateText(time = Date.now(), withTime = false) {
  const date = new Date(time);
  return (
    [date.getFullYear(), pad(date.getMonth() + 1), pad(date.getDate())].join('-') +
    (withTime ? ' ' + [pad(date.getHours()), pad(date.getMinutes())].join(':') : '')
  );
}
export const statusLabel = (row) =>
  ({ 2: '已通过', 3: '已驳回', 4: '已撤回' }[row.status] ||
  (row.stage === 'revision' ? '待补件' : '待' + (stages[row.stage] || '办理')));
export const createKey = () =>
  'ly-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2);

const field = (key, label, type = 'text', options = []) => ({ key, label, type, options });
const choose = (key, label, values) => field(key, label, 'select', values.split(' '));
const dates = [field('start', '开始日期', 'date'), field('end', '结束日期', 'date')];
const cost = (label) => field('amount_cents', label, 'money');
export const forms = {
  leave: {
    name: '请假',
    icon: 'calendar',
    fields: [
      choose('leave_type', '请假类型', '年假 事假 病假 调休 陪产假'),
      ...dates,
      field('deputy', '工作交接人'),
    ],
  },
  expenses: {
    name: '报销',
    icon: 'wallet',
    fields: [
      choose('category', '费用类型', '差旅 办公 业务招待'),
      field('date', '发生日期', 'date'),
      cost('报销合计（元）'),
      field('invoice', '发票号码'),
      field('payee', '收款人'),
    ],
  },
  seal: {
    name: '用章',
    icon: 'compose',
    fields: [
      choose('seal', '印章类型', '公章 合同章 财务章 业务专用章'),
      field('document', '用印文件'),
      field('copies', '用章份数', 'integer'),
      field('date', '使用日期', 'date'),
      choose('direction', '文件方向', '内部留存 对外送达'),
    ],
  },
  purchase: {
    name: '采购',
    icon: 'cart',
    fields: [
      choose('category', '采购品类', '包装 办公用品 原辅料 仓储设备 服务'),
      field('item', '采购内容'),
      field('quantity', '数量', 'integer'),
      field('price_cents', '含税单价（元）', 'money'),
      field('supplier', '供应商'),
      field('date', '期望到货日', 'date'),
    ],
  },
  contracts: {
    name: '合同',
    icon: 'paperclip',
    fields: [
      choose('category', '合同类型', '采购合同 服务合同 合作协议 保密协议'),
      field('counterparty', '合同相对方'),
      cost('合同金额（元）'),
      choose('risk', '风险等级', '低 中 高'),
      ...dates,
      field('revision', '合同版本'),
    ],
  },
  trip: {
    name: '出差',
    icon: 'paperplane',
    fields: [
      field('destination', '出差目的地'),
      choose('transport', '交通方式', '高铁 飞机 汽车 自驾'),
      ...dates,
      cost('预计差旅费（元）'),
    ],
  },
  outing: {
    name: '外出',
    icon: 'location',
    fields: [
      field('date', '外出日期', 'date'),
      field('start_time', '开始时间', 'time'),
      field('end_time', '结束时间', 'time'),
      field('destination', '前往地点'),
    ],
  },
};

export function initial(kind, original) {
  const draft = { title: original?.title || '', reason: original?.reason || '' };
  for (const f of forms[kind].fields) {
    const v = original?.[f.key];
    draft[f.key] =
      v != null
        ? f.type === 'money'
          ? (v / 100).toFixed(2)
          : String(v)
        : f.type === 'date'
        ? dateText()
        : f.type === 'time'
        ? f.key === 'start_time'
          ? '09:00'
          : '17:00'
        : f.type === 'select'
        ? f.options[0]
        : f.type === 'integer'
        ? '1'
        : '';
  }
  return draft;
}

export function parseCents(value) {
  const text = String(value).trim();
  if (!/^\d{1,10}(\.\d{1,2})?$/.test(text)) throw new Error('请填写金额，最多两位小数');
  const [whole, fraction = ''] = text.split('.');
  const amount = Number(whole) * 100 + Number(fraction.padEnd(2, '0'));
  if (amount > 100000000000) throw new Error('金额超过上限');
  return amount;
}
export function serialize(kind, draft) {
  const form = { kind, title: draft.title?.trim(), reason: draft.reason?.trim() };
  if (!form.title || !form.reason) throw new Error('请填写申请标题和说明');
  if (form.title.length > 100 || form.reason.length > 500)
    throw new Error('标题限100字，说明限500字');
  for (const f of forms[kind].fields) {
    const value = String(draft[f.key] ?? '').trim();
    if (!value) throw new Error('请填写' + f.label);
    if (
      f.type === 'text' &&
      value.length > ({ deputy: 60, revision: 60, invoice: 80 }[f.key] || 100)
    )
      throw new Error(f.label + '过长，请精简');
    if (
      f.type === 'integer' &&
      (!/^[1-9]\d*$/.test(value) || Number(value) > (f.key === 'copies' ? 99 : 1000000))
    )
      throw new Error(f.label + '无效');
    if (f.type === 'select' && !f.options.includes(value)) throw new Error('请选择' + f.label);
    if (
      f.type === 'date' &&
      (!/^\d{4}-\d{2}-\d{2}$/.test(value) ||
        !Number.isFinite(Date.parse(value)) ||
        new Date(value).toISOString().slice(0, 10) !== value)
    )
      throw new Error('日期无效');
    if (f.type === 'time' && !/^([01]\d|2[0-3]):[0-5]\d$/.test(value)) throw new Error('时间无效');
    form[f.key] =
      f.type === 'money' ? parseCents(value) : f.type === 'integer' ? Number(value) : value;
  }
  if (form.end && form.end < form.start) throw new Error('结束日期不能早于开始日期');
  if (form.end_time && form.end_time <= form.start_time) throw new Error('结束时间须晚于开始时间');
  const total = formTotal(form);
  if (total > 100000000000 || (['purchase', 'expenses'].includes(kind) && total <= 0))
    throw new Error('请核对申请金额');
  return form;
}
export const formTotal = (form) =>
  form.kind === 'purchase' ? form.quantity * form.price_cents : form.amount_cents || 0;
export function itinerary(form) {
  const route = ['manager'];
  if (
    form.kind === 'leave' &&
    (form.leave_type === '病假' || Date.parse(form.end) - Date.parse(form.start) >= 2 * 86400000)
  )
    route.push('hr');
  if (form.kind === 'expenses' || (form.kind === 'trip' && form.amount_cents >= 500000))
    route.push('finance');
  if (form.kind === 'seal') {
    if (form.seal === '合同章' || form.direction === '对外送达') route.push('legal');
    else if (form.seal === '财务章') route.push('finance');
  }
  if (form.kind === 'purchase') {
    route.push('buyer');
    if (form.category === '服务') route.push('legal');
    route.push('finance');
  }
  if (form.kind === 'contracts') {
    route.push('legal');
    if (form.risk === '高' || form.amount_cents >= 10000000) route.push('risk');
  }
  return route;
}

// Ticket payloads are case sensitive. Only extract a code; never navigate to a scanned URL.
export function scanTicket(raw, fallback = 'paper') {
  let text = String(raw || '').trim();
  for (let i = 0; i < 2 && text.includes('%'); i++) {
    try {
      text = decodeURIComponent(text);
    } catch {
      throw new Error('二维码格式无效');
    }
  }
  const m =
    text.match(/(?:^|[?&])(?:scene=)?([ht])=([A-Za-z0-9_-]{4,40})(?=$|[&#])/) ||
    text.match(/\/mall-api\/qr\/([ht])\/([A-Za-z0-9_-]{4,40})(?=$|[?#])/);
  if (m) return { kind: m[1] === 't' ? 'paper' : 'electronic', code: m[2] };
  if (!/^[A-Za-z0-9_-]{4,40}$/.test(text)) throw new Error('请扫描水票或输入有效票码');
  return { kind: fallback, code: text };
}
