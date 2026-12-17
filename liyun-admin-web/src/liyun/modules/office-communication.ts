import { pick } from '../model.ts'
import type { Resource, Values } from '../model.ts'
import { dated, department, departmentField, employee, field, integer, move, noteText, notes, numbered, recordId, relation, required, select, value } from './office-kit.ts'

const companyDomain = 'liyun.example'
const mailbox = (i: number) => `staff-${i}@${companyDomain}`
const validAddress = (address: string) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(address)
const addresses = (list: unknown) => [...new Set(String(list ?? '').split(/[,，;；\s]+/).map((item) => item.trim().toLowerCase()).filter(Boolean))]
const mailboxStates = ['待开通', '已开通', '待交接', '已停用'] as const

const accounts: Resource = {
  slug: 'mail-accounts', title: '企业邮箱账号', statuses: mailboxStates, initial: '待开通',
  description: '维护企业邮箱开通、外部收发授权、离职交接和停用。',
  fields: [relation('staff', '账号所属员工', 'hr-staff'), departmentField, required('email', '邮箱地址'),
    field('external', '已允许外部收发', 'switch', { default: false, readonly: true }), field('handover', '交接接收人'), notes('memo', '交接或授权说明')],
  seed: (i) => ({ title: `${employee(i)}企业邮箱`, staff: recordId('hr-staff', i), department: department(i), email: mailbox(i),
    status: pick(['已开通', '已开通', '待开通', '待交接', '已停用'], i), external: i % 5 === 1, handover: i % 5 === 4 ? employee(i + 1) : '' }),
  validate(v, ctx, previous) {
    const email = value(v.email).toLowerCase()
    if (!validAddress(email) || !email.endsWith(`@${companyDomain}`)) throw new Error(`请输入 ${companyDomain} 下的企业邮箱`)
    if (ctx.rows('mail-accounts').some((account) => account.id !== previous?.id && value(account.email).toLowerCase() === email)) throw new Error('该邮箱地址已存在')
  },
  actions: [move('mail-accounts', '确认开通', ['待开通'], '已开通', [], (_row, _input, ctx) => ({ activatedAt: ctx.now })),
    { label: '授权外部收发', from: ['已开通'], fields: [notes('memo', '授权依据', true)], run(row, input, ctx) {
      ctx.update('mail-accounts', row.id, { external: true, memo: noteText(input.memo, '授权依据') })
    } },
    { label: '收回外部收发权限', from: ['已开通'], run(row, _input, ctx) { ctx.update('mail-accounts', row.id, { external: false }) } },
    move('mail-accounts', '发起离职交接', ['已开通'], '待交接', [required('handover', '交接接收人'), notes('memo', '交接说明', true)], (_row, input) => ({ handover: input.handover, memo: noteText(input.memo, '交接说明'), external: false })),
    move('mail-accounts', '完成交接并停用', ['待交接', '待开通'], '已停用', [], (_row, _input, ctx) => ({ external: false, disabledAt: ctx.now }))],
}

const groups: Resource = {
  slug: 'mail-groups', title: '部门邮件群', statuses: ['已启用', '已暂停'], initial: '已启用',
  fields: [departmentField, required('alias', '群组邮件地址'), required('owner', '群组管理员'), notes('members', '成员邮箱（多个用逗号分隔）', true),
    select('access', '使用范围', ['本部门', '总部及分支', '全员'])],
  seed: (i) => ({ title: `${department(i)}邮件群 ${i}`, department: department(i), alias: `group-${i}@${companyDomain}`, owner: employee(i),
    members: [mailbox(pick([1, 2, 6, 7], i)), mailbox(pick([7, 11, 12, 16], i))].join('，'),
    access: pick(['本部门', '总部及分支', '全员'], i), status: i % 8 === 0 ? '已暂停' : '已启用' }),
  validate(v, ctx, previous) {
    const alias = value(v.alias).toLowerCase()
    if (!validAddress(alias) || !alias.endsWith(`@${companyDomain}`)) throw new Error('邮件群组须使用本企业邮箱域名')
    if (!addresses(v.members).length || addresses(v.members).some((item) => !validAddress(item) || !item.endsWith(`@${companyDomain}`))) throw new Error('请填写有效的企业成员邮箱')
    if (ctx.rows('mail-groups').some((group) => group.id !== previous?.id && value(group.alias).toLowerCase() === alias)) throw new Error('该群组邮箱地址已存在')
  },
  actions: [move('mail-groups', '暂停群发', ['已启用'], '已暂停'), move('mail-groups', '恢复使用', ['已暂停'], '已启用')],
}

const messageStatuses = ['草稿', '待发送', '已发送', '投递失败', '未读', '已读', '已归档'] as const
const mail: Resource = {
  slug: 'mail-messages', title: '企业邮箱收发', statuses: messageStatuses, initial: '草稿', titleLabel: '邮件主题',
  description: '本地记录发件、收件、回复和投递结果。外部联系人须取得账号授权。',
  fields: [relation('account', '发送账号', 'mail-accounts'), field('direction', '邮箱方向', 'text', { readonly: true, default: '发件' }),
    field('receiver', '收件邮箱'), relation('group', '邮件群组', 'mail-groups', false), field('cc', '抄送邮箱', 'text', { table: false }),
    notes('body', '邮件正文', true), field('attachment', '附件标识', 'text', { table: false }), field('delivery', '投递结果', 'text', { readonly: true }),
    field('sentAt', '发送时间', 'datetime', { readonly: true })],
  seed(i) {
    const status = pick(messageStatuses, i)
    const direction = ['已读', '未读'].includes(status) ? '收件' : '发件'
    return { title: `${department(i)}${pick(['日常协作', '合同材料确认', '库存核对', '月度业务汇总'], i)} ${i}`, direction, account: recordId('mail-accounts', i),
      sender: direction === '收件' ? mailbox(pick([1, 2, 6, 7, 11, 12], i + 1)) : mailbox(i),
      receiver: direction === '收件' ? mailbox(i) : mailbox(pick([1, 2, 6, 7, 11, 12], i)),
      body: '请查看当前事项附件，在约定日期前反馈办理进度。', attachment: `${numbered('EM', i)}.pdf`, status,
      delivery: status === '投递失败' ? '投递未完成，可核对收件地址后重试' : status === '已发送' ? '本机已送达' : '', sentAt: status === '已发送' ? `${dated(i)}T09:00` : '' }
  },
  validate(v) {
    if (!addresses(v.receiver).length && !value(v.group)) throw new Error('请填写收件邮箱或选择邮件群组')
    if ([...addresses(v.receiver), ...addresses(v.cc)].some((email) => !validAddress(email))) throw new Error('邮件地址格式不正确')
  },
  actions: [move('mail-messages', '放入发件队列', ['草稿', '投递失败'], '待发送'),
    { label: '执行模拟投递', from: ['待发送'], run(row, _input, ctx) {
      const account = ctx.find('mail-accounts', value(row.account))
      const group = row.group ? ctx.find('mail-groups', value(row.group)) : null
      const recipients = [...new Set([...addresses(row.receiver), ...addresses(row.cc), ...addresses(group?.members)])]
      const openAccounts = ctx.rows('mail-accounts').filter((recipient) => recipient.status === '已开通' && recipients.includes(value(recipient.email).toLowerCase()))
      const failure = !account || account.status !== '已开通' ? '发送账号未开通' : row.group && group?.status !== '已启用' ? '邮件群组未启用' :
        !recipients.length ? '缺少有效收件人' : recipients.some((email) => !validAddress(email)) ? '收件邮箱格式错误' :
          !account.external && recipients.some((email) => !email.endsWith(`@${companyDomain}`)) ? '发送账号没有外部收发权限' :
            openAccounts.length < recipients.filter((email) => email.endsWith(`@${companyDomain}`)).length ? '有未开通的企业收件邮箱' : ''
      if (failure) { ctx.update('mail-messages', row.id, { status: '投递失败', delivery: failure }); return }
      for (const recipient of openAccounts) {
        if (ctx.rows('mail-messages').some((item) => item.parent === row.id && item.account === recipient.id && item.direction === '收件')) continue
        ctx.create('mail-messages', { title: row.title, account: recipient.id, direction: '收件', sender: account?.email, receiver: recipient.email,
          body: row.body, attachment: row.attachment, sentAt: ctx.now, status: '未读', parent: row.id })
      }
      const delivered = recipients.filter((email) => !email.endsWith(`@${companyDomain}`)).length
      const delivery = `本机收件 ${openAccounts.length} 封${delivered ? `，外部模拟投递 ${delivered} 封` : ''}`
      ctx.update('mail-messages', row.id, { status: '已发送', delivery, sentAt: ctx.now })
    } },
    move('mail-messages', '标记为已读', ['未读'], '已读'),
    { label: '新建回复草稿', from: ['未读', '已读'], fields: [notes('body', '回复正文', true)], run(row, input, ctx) {
      if (!validAddress(value(row.sender))) throw new Error('当前收件记录缺少可回复的回邮地址')
      ctx.create('mail-messages', { title: `回复：${row.title}`, account: row.account, direction: '发件', receiver: row.sender,
        body: noteText(input.body, '回复正文'), parent: row.id, status: '草稿' })
    } },
    move('mail-messages', '归档邮件', ['已发送', '已读', '未读'], '已归档', [], (row, _input, ctx) => {
      const archive = ctx.rows('mail-archive').find((item) => item.message === row.id)
      const data: Values = { title: row.title, message: row.id, archivedAt: ctx.now, attachment: row.attachment, account: row.account, status: '保留中' }
      if (archive) ctx.update('mail-archive', archive.id, data)
      else ctx.create('mail-archive', { ...data, title: row.title })
    }),
  ],
}

const archive: Resource = {
  slug: 'mail-archive', title: '邮件附件归档', statuses: ['保留中', '已恢复'], initial: '保留中', hideCreate: true, hideEdit: true, hideDelete: true,
  fields: [relation('message', '来源邮件', 'mail-messages'), relation('account', '归属账号', 'mail-accounts'), field('attachment', '归档附件'), required('archivedAt', '归档时间', 'datetime')],
  seed: (i) => ({ title: `业务归档邮件 ${numbered('EM', i)}`, message: recordId('mail-messages', i), account: recordId('mail-accounts', i), attachment: `${numbered('EM', i)}.pdf`, archivedAt: `${dated(i)}T17:30`, status: i % 7 === 0 ? '保留中' : '已恢复' }),
  actions: [move('mail-archive', '恢复原邮件', ['保留中'], '已恢复', [], (row, _input, ctx) => {
    const original = ctx.find('mail-messages', value(row.message))
    if (!original || original.status !== '已归档') throw new Error('原邮件当前不处于归档状态')
    ctx.update('mail-messages', original.id, { status: original.direction === '收件' ? '已读' : '已发送' })
  })],
}

const noticeChannels = ['站内', '短信', '微信', '企业微信', '企业邮箱'] as const
const notices: Resource = {
  slug: 'enterprise-notices', title: '业务通知与投递', statuses: ['待发送', '已送达', '已读', '投递失败', '已取消'], initial: '待发送',
  description: '承接审批、日程、工资条与业务通知，记录各渠道的本地模拟投递和失败重试。',
  fields: [select('channel', '通知渠道', noticeChannels), required('receiver', '接收对象'), field('destination', '号码、地址或渠道标识'), field('source', '来源单号'),
    notes('summary', '通知内容', true), field('sentAt', '发送时间', 'datetime', { readonly: true }), field('retries', '重试次数', 'number', { readonly: true }), notes('failure', '失败说明')],
  seed: (i) => ({ title: `${pick(['审批提醒', '合同续签', '工作安排', '工资条提醒', '会议邀请'], i)} ${numbered('MSG', i)}`, channel: pick(noticeChannels, i), receiver: employee(i),
    destination: i % 5 < 2 ? '' : `contact-${i}`, source: numbered('NOTICE', i), summary: '请登录工作台查阅关联事项与办理截止时间。', status: pick(['待发送', '已送达', '已读', '投递失败', '已取消'], i), retries: i % 3 }),
  actions: [
    { label: '执行模拟投递', from: ['待发送', '投递失败'], fields: [field('destination', '投递地址或渠道标识（按需补充）')], run(row, input, ctx) {
      const destination = value(input.destination) || value(row.destination)
      let failure = ''
      if (row.channel === '短信' && !/^1\d{10}$/.test(destination)) failure = '缺少有效短信号码'
      if (row.channel === '企业邮箱' && !validAddress(destination)) failure = '企业邮箱地址未配置或格式不正确'
      if (['微信', '企业微信'].includes(value(row.channel)) && !destination) failure = '缺少渠道接收标识'
      ctx.update('enterprise-notices', row.id, { destination, failure, status: failure ? '投递失败' : '已送达', sentAt: failure ? '' : ctx.now,
        retries: Number(row.retries || 0) + (row.status === '投递失败' ? 1 : 0) })
    } },
    move('enterprise-notices', '标为已读', ['已送达'], '已读'), move('enterprise-notices', '取消投递', ['待发送', '投递失败'], '已取消'),
  ],
}

export const communicationResources = [accounts, groups, mail, archive, notices]
