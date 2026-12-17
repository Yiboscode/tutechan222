import { pick } from '../model.ts'
import type { Resource, Values } from '../model.ts'
import {
  amount, city, cityField, clockMinutes, dated, dayRange, department, departmentField, employee, field, hoursBetween,
  integer, money, move, noteText, notes, notify, nowDay, numbered, recordId, relation, required, roundMoney, select, value,
} from './office-kit.ts'

const jobs = ['城市协调员', '仓储专员', '行政专员', '会计', '客服组长', '采购专员', '软件测试', '业务经理'] as const
const levels = ['P1', 'P2', 'P3', 'P4', 'M1', 'M2'] as const
const staffRelation = relation('staff', '对应员工', 'hr-staff')

const staff: Resource = {
  slug: 'hr-staff', title: '员工档案', statuses: ['待入职', '试用期', '正式在职', '离职交接中', '已离职'], initial: '待入职',
  titleLabel: '员工姓名', description: '由入职、转正、调岗与离职动作维护状态及账号交接。证件号仅存脱敏标识。',
  fields: [required('number', '员工编号'), departmentField, cityField, select('job', '岗位', jobs), select('level', '职级', levels),
    required('supervisor', '直属主管'), required('start', '入职日期', 'date'), field('certTail', '证件尾号', 'text', { table: false }),
    field('certDue', '证件有效期', 'date', { table: false }), field('accountState', 'OA 账号状态', 'text', { readonly: true }), notes('handover', '交接说明')],
  seed(i) {
    const status = pick(['待入职', '试用期', '正式在职', '正式在职', '离职交接中', '已离职'], i)
    return { title: employee(i), number: numbered('EMP', i), department: department(i), city: city(i), job: pick(jobs, i), level: pick(levels, i),
      supervisor: employee(i + 1), start: dated(i, -180), certTail: String(1000 + i), certDue: dated(i, 790), status,
      accountState: status === '待入职' ? '未开通' : status === '已离职' ? '已停用' : '正常' }
  },
  validate(v, ctx, previous) {
    if (ctx.rows('hr-staff').some((person) => person.id !== previous?.id && value(person.number) === value(v.number))) throw new Error('员工编号已被使用')
    if (v.certTail && !/^\d{4}$/.test(value(v.certTail))) throw new Error('请输入四位证件尾号')
  },
  actions: [
    move('hr-staff', '确认入职并启用账号', ['待入职'], '试用期', [], (row, _input, ctx) => {
      if (value(row.start) > nowDay(ctx)) throw new Error('尚未到入职日期')
      if (!ctx.rows('mail-accounts').some((account) => account.staff === row.id)) {
        ctx.create('mail-accounts', { title: `${row.title}企业邮箱`, staff: row.id, department: row.department, email: `${value(row.number).toLowerCase()}@liyun.example`, external: false, status: '待开通' })
      }
      return { accountState: '正常' }
    }),
    move('hr-staff', '确认转正', ['试用期'], '正式在职', [notes('review', '转正意见', true)], (_row, input, ctx) => ({ regularAt: ctx.now, review: noteText(input.review, '转正意见') })),
    { label: '调岗', from: ['试用期', '正式在职'], fields: [departmentField, select('job', '新岗位', jobs), select('level', '新职级', levels), required('supervisor', '新直属主管'), notes('handover', '调岗交接说明', true)],
      run(row, input, ctx) {
        const handover = noteText(input.handover, '交接说明')
        ctx.update('hr-staff', row.id, { department: input.department, job: input.job, level: input.level, supervisor: input.supervisor, handover })
        for (const entry of ctx.rows('oa-directory').filter((record) => record.staff === row.id)) {
          ctx.update('oa-directory', entry.id, { department: input.department, role: input.job })
        }
      },
    },
    move('hr-staff', '发起离职交接', ['试用期', '正式在职'], '离职交接中', [required('delegate', '交接接收人'), notes('handover', '待交接事项', true)], (_row, input) => ({ delegate: input.delegate, handover: noteText(input.handover, '待交接事项') })),
    move('hr-staff', '完成交接并停用账号', ['离职交接中'], '已离职', [notes('handover', '交接结果', true)], (row, input, ctx) => {
      const handover = noteText(input.handover, '交接结果')
      for (const mailbox of ctx.rows('mail-accounts').filter((account) => account.staff === row.id && account.status !== '已停用')) {
        ctx.update('mail-accounts', mailbox.id, { status: '已停用', handover: row.delegate, external: false })
      }
      for (const entry of ctx.rows('oa-directory').filter((record) => record.staff === row.id)) ctx.update('oa-directory', entry.id, { status: '已隐藏' })
      return { handover, accountState: '已停用', exitAt: ctx.now }
    }),
    { label: '发送证件到期提醒', from: ['试用期', '正式在职'], run(row, _input, ctx) {
      if (!value(row.certDue)) throw new Error('请填写证件有效期')
      notify(ctx, '证件有效期提醒', row.title, row.id, `请核对证件有效期 ${row.certDue}`)
    } },
  ],
}

const labor: Resource = {
  slug: 'hr-labor-contracts', title: '劳动合同', statuses: ['草稿', '已签署', '待续签', '已终止', '已归档'], initial: '草稿',
  fields: [staffRelation, required('reference', '合同编号'), select('kind', '合同类型', ['固定期限', '无固定期限', '实习协议']),
    required('start', '生效日', 'date'), field('end', '到期日', 'date'), required('file', '签署附件标识'), field('signedAt', '签署时间', 'datetime', { readonly: true }), notes('note', '合同说明')],
  seed: (i) => ({ title: `${employee(i)}劳动合同`, staff: recordId('hr-staff', i), reference: numbered('LC', i), start: dated(i, -360), end: dated(i, 15 + i * 2),
    kind: pick(['固定期限', '固定期限', '实习协议'], i), file: `${numbered('LC', i)}.pdf`, status: pick(['草稿', '已签署', '待续签', '已终止', '已归档'], i) }),
  validate(v) { if (v.kind !== '无固定期限' || value(v.end)) dayRange(v.start, v.end) },
  actions: [move('hr-labor-contracts', '确认签署', ['草稿'], '已签署', [], (_row, _input, ctx) => ({ signedAt: ctx.now })),
    move('hr-labor-contracts', '发起续签', ['已签署'], '待续签', [], (row, _input, ctx) => {
      if (!value(row.end)) throw new Error('该合同无需按固定期限续签')
      const person = ctx.find('hr-staff', value(row.staff))
      notify(ctx, '劳动合同续签提醒', person?.title || '人事主管', row.id, `合同到期日 ${row.end}`)
    }),
    move('hr-labor-contracts', '终止合同', ['已签署', '待续签'], '已终止', [notes('note', '终止说明', true)], (_row, input) => ({ note: noteText(input.note, '终止说明') })),
    move('hr-labor-contracts', '归档合同', ['已终止'], '已归档')],
}

const shifts: Resource = {
  slug: 'hr-shifts', title: '班次排班', statuses: ['待启用', '启用中', '已停用'], initial: '待启用',
  fields: [departmentField, required('starts', '上班时间'), required('ends', '下班时间'), integer('breakMins', '休息分钟', 0, 180),
    required('days', '适用工作日'), required('effectiveOn', '生效日', 'date')],
  seed: (i) => ({ title: `${department(i)}${pick(['常规班', '早班', '白班'], i)}第 ${i} 组`, department: department(i), starts: i % 3 ? '09:00' : '08:00', ends: i % 3 ? '18:00' : '17:00',
    breakMins: 60, days: '周一至周五', effectiveOn: dated(i), status: pick(['待启用', '启用中', '已停用'], i) }),
  validate(v) {
    if (hoursBetween(v.starts, v.ends) * 60 <= Number(v.breakMins)) throw new Error('休息时间须小于班次总时长')
  },
  actions: [move('hr-shifts', '启用班次', ['待启用', '已停用'], '启用中'), move('hr-shifts', '停用班次', ['启用中'], '已停用')],
}

const attendance: Resource = {
  slug: 'hr-attendance', title: '考勤与补卡', statuses: ['待检查', '正常', '异常', '待核验', '已核验'], initial: '待检查',
  fields: [staffRelation, relation('shift', '适用班次', 'hr-shifts'), required('day', '考勤日期', 'date'), select('kind', '考勤类型', ['打卡', '请假', '加班', '外出', '调休']),
    field('arrival', '到岗时间'), field('departure', '离岗时间'), field('duration', '工时', 'number', { readonly: true }), notes('note', '补卡说明')],
  seed(i) {
    const status = pick(['待检查', '正常', '异常', '待核验', '已核验'], i)
    return { title: `${employee(i)} · ${dated(i)}考勤`, staff: recordId('hr-staff', i), shift: recordId('hr-shifts', i), day: dated(i), status,
      kind: pick(['打卡', '请假', '加班', '外出', '调休'], i), arrival: status === '异常' ? '' : '09:00', departure: '18:00', duration: status === '异常' ? 0 : 8, note: status === '待核验' ? '补交出勤记录待核实。' : '' }
  },
  actions: [
    { label: '检查打卡', from: ['待检查', '异常'], run(row, _input, ctx) {
      const shift = ctx.find('hr-shifts', value(row.shift))
      if (!shift || !value(row.arrival) || !value(row.departure)) { ctx.update('hr-attendance', row.id, { status: '异常', note: '缺少班次或打卡时间。' }); return }
      const duration = Math.max(0, hoursBetween(row.arrival, row.departure) - Number(shift.breakMins || 0) / 60)
      const mismatch = row.kind === '打卡' && (clockMinutes(row.arrival) > clockMinutes(shift.starts) || clockMinutes(row.departure) < clockMinutes(shift.ends))
      ctx.update('hr-attendance', row.id, { duration: roundMoney(duration), status: mismatch ? '异常' : '正常', note: mismatch ? '到岗或离岗与班次不符。' : '' })
    } },
    move('hr-attendance', '提交补卡', ['异常', '待检查'], '待核验', [required('arrival', '补卡到岗时间'), required('departure', '补卡离岗时间'), notes('note', '补卡原因', true)], (_row, input) => {
      hoursBetween(input.arrival, input.departure)
      return { arrival: input.arrival, departure: input.departure, note: noteText(input.note, '补卡原因') }
    }),
    move('hr-attendance', '核验补卡', ['待核验'], '已核验', [], (row, _input, ctx) => {
      const shift = ctx.find('hr-shifts', value(row.shift))
      return { duration: roundMoney(Math.max(0, hoursBetween(row.arrival, row.departure) - Number(shift?.breakMins || 0) / 60)) }
    }),
  ],
}

export function payrollTotals(v: Values) {
  const workdays = amount(v.workdays, '应计薪天数', false)
  const paidDays = amount(v.paidDays, '实计薪天数')
  if (paidDays > workdays) throw new Error('实计薪天数不能大于应计薪天数')
  const earnings = roundMoney(amount(v.baseSalary, '基本工资') * paidDays / workdays + amount(v.bonus || 0) + amount(v.allowance || 0))
  const deductions = roundMoney(amount(v.insurance || 0) + amount(v.tax || 0) + amount(v.otherDeductions || 0))
  if (deductions > earnings) throw new Error('扣款不能大于应发工资')
  return { earnings, deductions, net: roundMoney(earnings - deductions) }
}

const payroll: Resource = {
  slug: 'hr-payroll', title: '薪酬与工资条', statuses: ['待核算', '待复核', '待发放', '已发放'], initial: '待核算',
  description: '按实计薪天数计算应发与实发，保留发放回单。工资条开放状态逐人登记。',
  fields: [staffRelation, required('period', '计薪月份'), money('baseSalary', '基本工资'), integer('workdays', '应计薪天数', 1, 31), integer('paidDays', '实计薪天数', 0, 31),
    money('bonus', '奖金'), money('allowance', '补贴'), money('insurance', '社保及公积金'), money('tax', '个税扣缴额'), money('otherDeductions', '其他扣款'),
    money('earnings', '应发工资', true), money('deductions', '扣款合计', true), money('net', '实发工资', true),
    field('slipVisible', '可查看工资条', 'switch', { readonly: true }), field('receipt', '工资发放回单', 'text', { readonly: true })],
  seed(i) {
    const values = { baseSalary: 4200 + i * 35, workdays: 22, paidDays: 20 + i % 3, bonus: 200 + i * 5, allowance: 280, insurance: 680, tax: 60, otherDeductions: 0 }
    const status = pick(['待核算', '待复核', '待发放', '已发放'], i)
    return { title: `${employee(i)} ${dated(i).slice(0, 7)}薪酬`, staff: recordId('hr-staff', i), period: dated(i).slice(0, 7), status, ...values, ...payrollTotals(values),
      slipVisible: status === '已发放', receipt: status === '已发放' ? numbered('PAYROLL', i) : '' }
  },
  validate: payrollTotals,
  actions: [move('hr-payroll', '计算薪资', ['待核算', '待复核'], '待复核', [], (row) => payrollTotals(row)),
    move('hr-payroll', '审核薪资', ['待复核'], '待发放', [], (row) => payrollTotals(row)),
    move('hr-payroll', '登记发放', ['待发放'], '已发放', [required('receipt', '发放回单编号')], (_row, input, ctx) => ({ receipt: noteText(input.receipt, '回单编号'), paidAt: ctx.now })),
    { label: '发放个人工资条', from: ['已发放'], run(row, _input, ctx) {
      if (row.slipVisible) throw new Error('个人工资条已经发放')
      const person = ctx.find('hr-staff', value(row.staff))
      if (!person) throw new Error('未找到对应员工')
      notify(ctx, `工资条已发放：${row.period}`, person.title, row.id, '请使用个人账号查看本人记录。')
      ctx.update('hr-payroll', row.id, { slipVisible: true })
    } }],
}

const performance: Resource = {
  slug: 'hr-performance', title: '绩效目标与评分', statuses: ['待确认', '执行中', '待复核', '已归档'], initial: '待确认',
  fields: [staffRelation, departmentField, required('period', '考核周期'), notes('goals', '目标与交付标准', true),
    field('score', '绩效得分', 'number', { readonly: true }), notes('assessment', '考核说明'), field('reviewedBy', '复核人', 'text', { readonly: true })],
  seed: (i) => ({ title: `${employee(i)}绩效 ${dated(i).slice(0, 7)}`, staff: recordId('hr-staff', i), department: department(i), period: dated(i).slice(0, 7),
    goals: '验收交付质量和周期内响应情况；渠道佣金在独立经营台账记录。', score: 72 + i % 27, status: pick(['待确认', '执行中', '待复核', '已归档'], i) }),
  actions: [move('hr-performance', '确认目标', ['待确认'], '执行中'),
    move('hr-performance', '登记评分', ['执行中'], '待复核', [integer('score', '评分', 0, 100), notes('assessment', '评分依据', true)], (_row, input) => {
      const score = amount(input.score, '评分')
      if (score > 100) throw new Error('评分不能超过 100')
      return { score, assessment: noteText(input.assessment, '评分依据') }
    }), move('hr-performance', '复核归档', ['待复核'], '已归档', [], (_row, _input, ctx) => ({ reviewedBy: ctx.actor }))],
}

const positions: Resource = {
  slug: 'hr-positions', title: '招聘岗位', statuses: ['待发布', '招聘中', '已暂停', '已结束'], initial: '待发布',
  fields: [departmentField, cityField, select('role', '岗位类型', jobs), integer('capacity', '招聘人数', 1), field('hired', '已入职人数', 'number', { readonly: true }), required('owner', '招聘负责人'), notes('profile', '任职要求', true)],
  seed: (i) => ({ title: `${city(i)}${pick(jobs, i)}`, department: department(i), city: city(i), role: pick(jobs, i), capacity: 2 + i % 6, hired: i % 2,
    owner: employee(i), profile: '具备本岗位实务能力，可完成交接、记录与跨部门协作。', status: pick(['待发布', '招聘中', '已暂停', '已结束'], i) }),
  actions: [move('hr-positions', '发布岗位', ['待发布', '已暂停'], '招聘中'), move('hr-positions', '暂停招聘', ['招聘中'], '已暂停'), move('hr-positions', '结束招聘', ['招聘中', '已暂停'], '已结束')],
}

const recruitment: Resource = {
  slug: 'hr-recruitment', title: '招聘与面试', titleLabel: '候选人', statuses: ['待筛选', '待面试', '待录用审核', '已录用', '已入职', '已淘汰'], initial: '待筛选',
  fields: [relation('position', '应聘岗位', 'hr-positions'), select('source', '简历来源', ['招聘平台', '内部推荐', '校园招聘', '人才库']),
    required('resume', '简历附件标识'), field('interview', '面试时间', 'datetime'), field('interviewer', '面试官'), notes('feedback', '面试意见'), field('entryOn', '预计入职日', 'date')],
  seed: (i) => ({ title: employee(i + 3), position: recordId('hr-positions', i), source: pick(['招聘平台', '内部推荐', '校园招聘', '人才库'], i),
    resume: `${numbered('CV', i)}.pdf`, interview: `${dated(i, 5)}T15:00`, interviewer: employee(i), entryOn: dated(i, 15),
    status: pick(['待筛选', '待面试', '待录用审核', '已录用', '已入职', '已淘汰'], i) }),
  actions: [move('hr-recruitment', '安排面试', ['待筛选'], '待面试', [required('interview', '面试时间', 'datetime'), required('interviewer', '面试官')], (_row, input) => ({ interview: input.interview, interviewer: input.interviewer })),
    move('hr-recruitment', '提交录用审核', ['待面试'], '待录用审核', [notes('feedback', '面试结论', true)], (_row, input) => ({ feedback: noteText(input.feedback, '面试结论') })),
    move('hr-recruitment', '通过录用审核', ['待录用审核'], '已录用', [required('entryOn', '预计入职日', 'date')], (_row, input) => ({ entryOn: input.entryOn })),
    move('hr-recruitment', '登记入职并建员工档案', ['已录用'], '已入职', [required('number', '员工编号')], (row, input, ctx) => {
      const position = ctx.find('hr-positions', value(row.position))
      if (!position || position.status !== '招聘中' || Number(position.hired || 0) >= Number(position.capacity)) throw new Error('对应岗位已无可用名额')
      if (value(row.entryOn) > nowDay(ctx)) throw new Error('尚未到预计入职日期')
      const number = noteText(input.number, '员工编号')
      if (ctx.rows('hr-staff').some((person) => person.number === number)) throw new Error('员工编号已被使用')
      const person = ctx.create('hr-staff', { title: row.title, number, department: position.department, city: position.city, job: position.role,
        level: 'P1', supervisor: position.owner, start: row.entryOn, accountState: '未开通', status: '待入职' })
      ctx.update('hr-positions', position.id, { hired: Number(position.hired || 0) + 1 })
      return { employeeId: person.id }
    }),
    move('hr-recruitment', '终止候选流程', ['待筛选', '待面试', '待录用审核'], '已淘汰', [notes('feedback', '终止原因', true)], (_row, input) => ({ feedback: noteText(input.feedback, '终止原因') }))],
}

const training: Resource = {
  slug: 'hr-training', title: '培训计划与记录', statuses: ['待发布', '报名中', '已开课', '已归档'], initial: '待发布',
  fields: [departmentField, required('teacher', '讲师'), required('day', '开课日期', 'date'), required('place', '地点或线上会议'), integer('capacity', '计划人数', 1),
    field('attended', '实到人数', 'number', { readonly: true }), field('passed', '通过人数', 'number', { readonly: true }), notes('topics', '培训主题', true)],
  seed: (i) => ({ title: `${pick(['入职培训', '食品品控', '售后服务', '岗位合规', '仓储交接'], i)} · ${department(i)}`, department: department(i), teacher: employee(i), day: dated(i, 5),
    place: `${city(i)}培训室`, capacity: 12 + i % 22, attended: i % 4 ? 0 : 10, passed: i % 4 ? 0 : 9, topics: '通过案例培训并记录签到及考核结果。', status: pick(['待发布', '报名中', '已开课', '已归档'], i) }),
  actions: [move('hr-training', '发布培训', ['待发布'], '报名中'), move('hr-training', '开始培训', ['报名中'], '已开课'),
    move('hr-training', '录入出勤并归档', ['已开课'], '已归档', [integer('attended', '实到人数'), integer('passed', '通过人数')], (row, input) => {
      const attended = amount(input.attended, '实到人数')
      const passed = amount(input.passed, '通过人数')
      if (!Number.isInteger(attended) || !Number.isInteger(passed) || passed > attended || attended > Number(row.capacity)) throw new Error('通过人数不得超过实到人数，实到不得超过计划人数')
      return { attended, passed }
    })],
}

export const peopleResources = [staff, labor, shifts, attendance, payroll, performance, positions, recruitment, training]
