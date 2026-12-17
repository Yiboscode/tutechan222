import { pick } from '../model.ts'
import type { Context, Resource, Row, Values } from '../model.ts'
import {
  city, clockMinutes, dated, department, departmentField, employee, field, hoursBetween, integer,
  move, noteText, notes, notify, numbered, recordId, relation, required, select, value,
} from './office-kit.ts'

const readers = ['全体员工', '指定部门', '指定城市', '总部员工'] as const

function publication(slug: string, title: string, topics: readonly string[]): Resource {
  const statuses = ['草稿', '待发布', '已发布', '已撤回'] as const
  return {
    slug, title, statuses, initial: '草稿',
    description: '设置接收对象、发布时间并查看已读情况。撤回后保留阅读记录。',
    fields: [select('category', '栏目', topics), select('audience', '阅读对象', readers), departmentField,
      required('owner', '发布负责人'), required('publishAt', '计划发布时间', 'datetime'),
      integer('readerTotal', '目标人数', 1), field('readCount', '已读人数', 'number', { readonly: true }),
      notes('content', '正文', true), field('publishedAt', '实际发布时间', 'datetime', { readonly: true })],
    seed(i) {
      const category = pick(topics, i)
      const status = pick(statuses, i)
      const readerTotal = 32 + i
      return { title: `${department(i)}${category} · 第 ${i} 期`, category, audience: pick(readers, i), department: department(i), owner: employee(i),
        status, publishAt: `${dated(i)}T09:30`, readerTotal, readCount: status === '已发布' ? Math.floor(readerTotal * 0.8) : 0,
        content: `请${department(i)}于本周五前核对第 ${i} 期${category}安排，并向本部门负责人反馈进度。`, publishedAt: status === '已发布' ? `${dated(i)}T09:30` : '' }
    },
    actions: [
      move(slug, '提交发布', ['草稿', '已撤回'], '待发布'),
      move(slug, '发布', ['待发布'], '已发布', [], (row, _input, ctx) => {
        const planned = Date.parse(value(row.publishAt))
        if (!Number.isFinite(planned)) throw new Error('请填写有效的计划发布时间')
        if (planned > Date.parse(ctx.now)) throw new Error('尚未到计划发布时间')
        notify(ctx, row.title, value(row.audience), row.id, value(row.content))
        return { publishedAt: ctx.now, readCount: 0, lastReader: '' }
      }),
      {
        label: '标记已读', from: ['已发布'], run(row, _input, ctx) {
          const seen = value(row.readers).split('、').filter(Boolean)
          if (seen.includes(ctx.actor)) throw new Error('当前用户已读')
          const readCount = Number(row.readCount || 0) + 1
          if (readCount > Number(row.readerTotal)) throw new Error('目标人员已全部阅读')
          ctx.update(slug, row.id, { readCount, readers: [...seen, ctx.actor].join('、'), lastReader: ctx.actor })
        },
      },
      move(slug, '撤回发布', ['已发布', '待发布'], '已撤回', [notes('reason', '撤回原因', true)], (_r, input) => ({ withdrawalReason: noteText(input.reason, '撤回原因') })),
    ],
  }
}

const announcements = publication('oa-announcements', '公告通知', ['公司制度', '节假日通知', '工作安排', '安全通报'])
const news = publication('oa-news', '公司新闻', ['企业动态', '城市运营', '公益活动', '员工风采'])

const calendar: Resource = {
  slug: 'oa-calendar', title: '日程安排', statuses: ['已安排', '已完成', '已取消'], initial: '已安排',
  description: '管理个人日程和部门共享日程，支持提醒与结果登记。',
  fields: [select('kind', '日程类型', ['客户拜访', '部门协作', '个人事项', '到期提醒']), departmentField,
    required('owner', '负责人'), required('starts', '开始时间', 'datetime'), required('ends', '结束时间', 'datetime'),
    select('visibility', '可见范围', ['个人', '本部门', '参与者']), field('place', '地点'), notes('result', '处理结果')],
  validate(values) {
    const starts = Date.parse(value(values.starts))
    const ends = Date.parse(value(values.ends))
    if (!Number.isFinite(starts) || !Number.isFinite(ends) || ends <= starts) throw new Error('日程结束时间须晚于开始时间')
  },
  seed(i) {
    const kind = pick(['客户拜访', '部门协作', '个人事项', '到期提醒'], i)
    return { title: `${kind} · ${department(i)}第 ${i} 项`, kind, status: pick(['已安排', '已完成', '已取消'], i), department: department(i), owner: employee(i),
      starts: `${dated(i, 7)}T09:30`, ends: `${dated(i, 7)}T11:00`, visibility: pick(['个人', '本部门', '参与者'], i), place: `${city(i)}办公区` }
  },
  actions: [move('oa-calendar', '登记完成', ['已安排'], '已完成', [notes('result', '处理结果', true)], (_row, input) => ({ result: noteText(input.result, '处理结果') })),
    move('oa-calendar', '取消日程', ['已安排'], '已取消'),
    { label: '发出提醒', from: ['已安排'], run(row, _input, ctx) { notify(ctx, `日程提醒：${row.title}`, value(row.owner), row.id, `${row.starts} · ${row.place || '请查看日程详情'}`) } }],
}

const plans: Resource = {
  slug: 'oa-plans', title: '工作计划', statuses: ['草稿', '待确认', '进行中', '已完成', '已归档'], initial: '草稿',
  description: '登记目标、认领计划、更新完成量并保留验收结果。',
  fields: [departmentField, required('owner', '负责人'), select('cycle', '计划周期', ['周计划', '月计划', '季度计划']),
    required('due', '截止日期', 'date'), integer('target', '目标数量', 1), field('done', '完成数量', 'number', { readonly: true }),
    field('progress', '完成率', 'number', { readonly: true, help: '单位：%' }), notes('deliverable', '目标与交付物', true), notes('review', '验收记录')],
  seed(i) {
    const target = 7 + i % 18
    const status = pick(['草稿', '待确认', '进行中', '已完成', '已归档'], i)
    const done = ['已完成', '已归档'].includes(status) ? target : status === '进行中' ? Math.floor(target / 2) : 0
    return { title: `${department(i)}工作计划 ${numbered('PLAN', i)}`, department: department(i), owner: employee(i),
      cycle: pick(['周计划', '月计划', '季度计划'], i), due: dated(i, 18), target, done, progress: Math.round(done / target * 100), status,
      deliverable: `整理并复核 ${target} 份业务资料，提交给负责人确认。` }
  },
  actions: [move('oa-plans', '提交计划', ['草稿'], '待确认'), move('oa-plans', '确认计划', ['待确认'], '进行中'),
    {
      label: '更新进度', from: ['进行中'], fields: [integer('done', '累计完成数量')], run(row, input, ctx) {
        const done = Number(input.done)
        const target = Number(row.target)
        if (!Number.isInteger(done) || done < Number(row.done || 0) || done > target) throw new Error('累计完成量不能减少或超过目标数量')
        ctx.update('oa-plans', row.id, { done, progress: Math.round(done / target * 100) })
      },
    },
    move('oa-plans', '完成验收', ['进行中'], '已完成', [notes('review', '验收记录', true)], (row, input) => {
      if (Number(row.done) < Number(row.target)) throw new Error('目标尚未全部完成')
      return { review: noteText(input.review, '验收记录') }
    }), move('oa-plans', '归档', ['已完成'], '已归档')],
}

const reports: Resource = {
  slug: 'oa-reports', title: '周报月报', statuses: ['草稿', '待点评', '待补交', '已点评', '已归档'], initial: '草稿',
  description: '按部门提交周报和月报，主管可点评或要求补交。补交保留版本号。',
  fields: [select('kind', '报表周期', ['周报', '月报']), departmentField, required('author', '填报人'),
    required('due', '应交日期', 'date'), field('submittedAt', '实际提交', 'datetime', { readonly: true }),
    field('version', '版本', 'number', { default: 1, readonly: true }), notes('content', '工作进展', true),
    notes('nextPlan', '下期计划', true), notes('comment', '主管点评')],
  seed(i) {
    const kind = pick(['周报', '月报'], i)
    const status = pick(['草稿', '待点评', '待补交', '已点评', '已归档'], i)
    return { title: `${department(i)}${kind} · ${dated(i)} · ${employee(i)}`, kind, status, department: department(i), author: employee(i), due: dated(i, 3),
      version: status === '待补交' ? 2 : 1, submittedAt: status === '草稿' ? '' : `${dated(i)}T16:30`,
      content: `本期完成 ${5 + i % 11} 项服务回访，两个待解决事项已列入下一周期计划。`, nextPlan: '核对未关闭事项，与对应部门确认负责人和完成日。',
      comment: status === '已点评' ? '已核对工作进展，请跟踪未完事项。' : '' }
  },
  actions: [move('oa-reports', '提交报告', ['草稿', '待补交'], '待点评', [], (row, _input, ctx) => ({ submittedAt: ctx.now, version: Number(row.version || 1) + (row.status === '待补交' ? 1 : 0) })),
    move('oa-reports', '要求补交', ['待点评'], '待补交', [notes('comment', '补交意见', true)], (row, input, ctx) => {
      const comment = noteText(input.comment, '补交意见')
      notify(ctx, '报告待补交', value(row.author), row.id, comment)
      return { comment }
    }), move('oa-reports', '提交点评', ['待点评'], '已点评', [notes('comment', '点评内容', true)], (_row, input) => ({ comment: noteText(input.comment, '点评内容') })),
    move('oa-reports', '归档', ['已点评'], '已归档')],
}

const rooms = ['一号会议室', '二号会议室', '培训室', '接待室', '视频会议室', '城市会议室'] as const

export function checkMeeting(values: Values, ctx: Context, previous?: Row) {
  const starts = clockMinutes(values.starts)
  const ends = clockMinutes(values.ends)
  hoursBetween(values.starts, values.ends)
  if (!value(values.day)) throw new Error('请选择会议日期')
  if ((values.status || '草稿') !== '已预约') return
  const conflict = ctx.rows('oa-meetings').find((row) =>
    row.id !== previous?.id && row.status === '已预约' && row.room === values.room && row.day === values.day &&
    starts < clockMinutes(row.ends) && ends > clockMinutes(row.starts),
  )
  if (conflict) throw new Error(`${values.room}在该时段已有「${conflict.title}」`)
}

const meetings: Resource = {
  slug: 'oa-meetings', title: '会议室与纪要', statuses: ['草稿', '已预约', '已完成', '已取消'], initial: '草稿',
  description: '预约时校验同日同会议室的重叠时段，结束后记录纪要与负责人。',
  fields: [select('room', '会议室', rooms), departmentField, required('host', '主持人'), required('day', '会议日期', 'date'),
    field('starts', '开始时间', 'text', { required: true, help: '24 小时制，例如 09:00' }),
    field('ends', '结束时间', 'text', { required: true, help: '24 小时制，例如 10:30' }),
    required('participants', '参会人员'), notes('agenda', '会议议题', true), notes('minutes', '会议纪要'),
    field('minutesAt', '纪要完成时间', 'datetime', { readonly: true })],
  validate: checkMeeting,
  seed(i) {
    return { title: `${department(i)}工作协调会 ${numbered('MT', i)}`, room: pick(rooms, i), department: department(i), host: employee(i),
      status: pick(['草稿', '已预约', '已完成', '已取消'], i), day: dated(i, 7), starts: '09:00', ends: '10:00',
      participants: `${employee(i + 2)}、${employee(i + 5)}`, agenda: '核对待办事项和本周部门交付安排。', minutes: i % 4 === 3 ? '明确本周交付节点并分配后续行动。' : '' }
  },
  actions: [move('oa-meetings', '确认预约', ['草稿'], '已预约', [], (row, _input, ctx) => checkMeeting({ ...row, status: '已预约' }, ctx, row)),
    move('oa-meetings', '录入纪要', ['已预约'], '已完成', [notes('minutes', '会议纪要', true), notes('item', '后续行动（选填）'), field('owner', '行动负责人'), field('due', '行动截止日', 'date')], (row, input, ctx) => {
      const minutes = noteText(input.minutes, '会议纪要')
      if (value(input.item)) {
        if (!value(input.owner) || !value(input.due)) throw new Error('创建行动项须填写负责人和截止日期')
        ctx.create('oa-meeting-actions', { title: value(input.item), meeting: row.id, owner: value(input.owner), due: value(input.due), status: '待处理' })
      }
      return { minutes, minutesAt: ctx.now }
    }), move('oa-meetings', '取消预约', ['已预约'], '已取消')],
}

const meetingActions: Resource = {
  slug: 'oa-meeting-actions', title: '会议行动项', statuses: ['待处理', '进行中', '已完成', '已取消'], initial: '待处理',
  fields: [relation('meeting', '来源会议', 'oa-meetings'), required('owner', '负责人'), required('due', '截止日', 'date'), notes('result', '执行结果')],
  seed: (i) => ({ title: `跟踪${department(i)}会议决议 ${i}`, meeting: recordId('oa-meetings', i), owner: employee(i), due: dated(i, 10),
    status: pick(['待处理', '进行中', '已完成', '已取消'], i), result: i % 4 === 3 ? '已向参会人员反馈并留存材料。' : '' }),
  actions: [move('oa-meeting-actions', '开始执行', ['待处理'], '进行中'), move('oa-meeting-actions', '完成行动项', ['待处理', '进行中'], '已完成', [notes('result', '执行结果', true)], (_r, input) => ({ result: noteText(input.result, '执行结果') })),
    move('oa-meeting-actions', '取消行动项', ['待处理', '进行中'], '已取消')],
}

const documentKinds = ['制度文件', '合同档案', '产品资料', '运营档案', '人事档案'] as const
const documents: Resource = {
  slug: 'oa-documents', title: '文档与档案', statuses: ['草稿', '已发布', '已归档'], initial: '草稿',
  description: '按目录和访问范围查看文档。更新版本后可在版本记录中追溯原文件。',
  fields: [select('kind', '档案类别', documentKinds), required('folder', '目录'), departmentField, required('owner', '保管人'),
    select('access', '访问范围', ['总部可见', '本部门可见', '授权借阅']), field('version', '版本', 'number', { readonly: true, default: 1 }),
    required('file', '附件标识'), notes('summary', '内容摘要'), field('archivedAt', '归档时间', 'datetime', { readonly: true, table: false })],
  seed(i) {
    const kind = pick(documentKinds, i)
    return { title: `${department(i)}${kind} ${numbered('DOC', i)}`, kind, folder: `${department(i)}/${kind}`, department: department(i), owner: employee(i),
      access: pick(['总部可见', '本部门可见', '授权借阅'], i), file: `${numbered('DOC', i)}.pdf`, version: i % 5 + 1,
      status: pick(['草稿', '已发布', '已归档'], i), summary: `${kind}的审批背景、适用范围及责任人。` }
  },
  actions: [move('oa-documents', '发布文档', ['草稿'], '已发布'),
    move('oa-documents', '发布新版本', ['已发布'], '已发布', [required('file', '新附件标识'), notes('summary', '版本变更说明', true)], (row, input, ctx) => {
      const file = noteText(input.file, '新附件标识')
      if (file === row.file) throw new Error('请提供与当前版本不同的附件标识')
      const summary = noteText(input.summary, '版本变更说明')
      const version = Number(row.version || 1)
      ctx.create('oa-doc-versions', { title: `${row.title} V${version}`, document: row.id, file: row.file, version, updatedBy: ctx.actor, summary: row.summary, status: '历史版本' })
      return { file, version: version + 1, summary }
    }),
    move('oa-documents', '归档文档', ['已发布'], '已归档', [], (row, _input, ctx) => {
      if (ctx.rows('oa-borrows').some((loan) => loan.document === row.id && loan.status === '借阅中')) throw new Error('仍有该档案的未归还借阅，请先办理归还')
      return { archivedAt: ctx.now }
    })],
}

const versions: Resource = {
  slug: 'oa-doc-versions', title: '档案版本记录', statuses: ['历史版本'], initial: '历史版本', hideCreate: true, hideEdit: true, hideDelete: true,
  fields: [relation('document', '所属档案', 'oa-documents'), integer('version', '版本', 1), required('file', '附件标识'), required('updatedBy', '保留人'), notes('summary', '版本说明')],
  seed: (i) => ({ title: `档案 ${numbered('DOC', i)} V1`, status: '历史版本', document: recordId('oa-documents', i), version: 1, file: `${numbered('DOC', i)}-V1.pdf`, updatedBy: employee(i), summary: '记录当时的附件与发布口径。' }),
}

const borrows: Resource = {
  slug: 'oa-borrows', title: '档案借阅', statuses: ['待审核', '借阅中', '已归还', '已驳回', '已撤回'], initial: '待审核',
  fields: [relation('document', '借阅档案', 'oa-documents'), required('borrower', '借阅人'), departmentField, required('due', '计划归还日', 'date'),
    notes('purpose', '借阅用途', true), field('returnedAt', '实际归还时间', 'datetime', { readonly: true }), notes('review', '审核意见')],
  seed: (i) => ({ title: `档案借阅 ${numbered('LIB', i)}`, document: recordId('oa-documents', i), borrower: employee(i), department: department(i),
    due: dated(i, 22), status: pick(['待审核', '借阅中', '已归还', '已驳回', '已撤回'], i), purpose: '按职责核对工作资料和合同条款。' }),
  actions: [move('oa-borrows', '同意借阅', ['待审核'], '借阅中', [], (row, _input, ctx) => {
    if (ctx.find('oa-documents', value(row.document))?.status !== '已发布') throw new Error('请先确认档案处于已发布状态')
    if (ctx.rows('oa-borrows').some((loan) => loan.id !== row.id && loan.document === row.document && loan.borrower === row.borrower && loan.status === '借阅中')) throw new Error('该借阅人尚有此档案未归还')
  }), move('oa-borrows', '归还档案', ['借阅中'], '已归还', [], (_row, _input, ctx) => ({ returnedAt: ctx.now })),
    move('oa-borrows', '驳回申请', ['待审核'], '已驳回', [notes('review', '审核意见', true)], (_row, input) => ({ review: noteText(input.review, '审核意见') })),
    move('oa-borrows', '撤回申请', ['待审核'], '已撤回')],
}

const directory: Resource = {
  slug: 'oa-directory', title: '组织通讯录', statuses: ['可见', '已隐藏'], initial: '可见',
  fields: [relation('staff', '所属员工', 'hr-staff'), departmentField, required('role', '岗位'), required('extension', '内线'), required('email', '企业邮箱'),
    select('access', '可见范围', ['总部及分支', '同部门', '同城市'])],
  seed: (i) => ({ title: employee(i), staff: recordId('hr-staff', i), department: department(i), role: pick(['部门主管', '业务专员', '内勤', '城市协调员'], i),
    extension: String(8000 + i), email: `contact-${i}@liyun.example`, access: pick(['总部及分支', '同部门', '同城市'], i), status: i % 10 === 0 ? '已隐藏' : '可见' }),
  actions: [move('oa-directory', '隐藏条目', ['可见'], '已隐藏'), move('oa-directory', '恢复可见', ['已隐藏'], '可见')],
}

export const collaborationResources = [announcements, news, calendar, plans, reports, meetings, meetingActions, documents, versions, borrows, directory]
