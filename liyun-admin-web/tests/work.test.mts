import assert from 'node:assert/strict'
import test from 'node:test'
import { officeAccess, dutyNames, workApi, WorkFailure, money, toCents } from '../src/liyun/work.ts'

test('移动协同使用同源 Cookie 和 CSRF，不传浏览器模拟身份', async () => {
  const calls: { uri: string; options: RequestInit }[] = []
  const api = workApi(
    () => 'random-csrf',
    async (uri, options) => {
      calls.push({ uri: String(uri), options: options ?? {} })
      return Response.json({ data: { id: 'a' } })
    }
  )
  assert.deepEqual(await api('/work/me'), { id: 'a' })
  await api('/work/applications/a/decision', { action: 'approve', version: 1 })
  await api('/work/staff/person', { duties: ['employee'], department: '运营部' }, 'PUT')
  assert.deepEqual(
    calls.map((call) => call.options.method),
    ['GET', 'POST', 'PUT']
  )
  assert.equal(calls[0].uri, '/mall-api/work/me')
  for (const [index, call] of calls.entries()) {
    assert.equal(call.options.credentials, 'same-origin')
    assert.equal(call.options.redirect, 'error')
    const headers = new Headers(call.options.headers)
    assert.equal(headers.has('Authorization'), false)
    assert.equal(headers.get('X-CSRF-Token'), index === 0 ? null : 'random-csrf')
  }
  assert.deepEqual(JSON.parse(String(calls[1].options.body)), { action: 'approve', version: 1 })
})
test('未登录操作、外站请求和不允许的路径不会发往服务端', async () => {
  let count = 0
  const api = workApi(
    () => '',
    async () => {
      count++
      return Response.json({ data: {} })
    }
  )
  await assert.rejects(api('/work/applications', {}), WorkFailure)
  for (const url of ['//example.org', '/admin/settings', '/work/../auth/login', 'http://example.org'])
    await assert.rejects(api(url), WorkFailure)
  assert.equal(count, 0)
  await api('/auth/login', { username: 'viewer' })
  assert.equal(count, 1)
})
test('版本冲突和服务未启动时明确返回失败，不写模拟数据', async () => {
  const conflict = workApi(
    () => 'csrf',
    async () => Response.json({ error: { code: 'STALE', message: '状态已变更' } }, { status: 409 })
  )
  await assert.rejects(conflict('/work/applications/a/decision', { action: 'approve' }), {
    status: 409,
    code: 'STALE',
    message: '状态已变更',
  })
  const missing = workApi(
    () => '',
    async () => new Response('<html></html>')
  )
  await assert.rejects(missing('/work/me'), /业务服务尚未连接/)
})
test('预算输入按整数分入账并拒绝无效金额', () => {
  assert.equal(toCents('800.07'), 80007)
  assert.equal(toCents('0.1'), 10)
  assert.equal(money(19900), '¥199.00')
  for (const v of ['0.011', '-1', '1e9', '1000000000.01', 'abc', ''])
    assert.throws(() => toCents(v), WorkFailure)
})
test('员工开户仅开放城市列表和创建账号，不赋予其它账户接口', async () => {
  const seen: string[] = []
  const api = workApi(
    () => 'csrf',
    async (uri, options) => {
      seen.push(options!.method + ' ' + String(uri))
      return Response.json({ data: {} })
    }
  )
  await api('/cities')
  await api('/admin/users', { role: 'rider', city_id: 'demo' })
  await assert.rejects(api('/cities', {}), WorkFailure)
  await assert.rejects(api('/admin/users'), WorkFailure)
  await assert.rejects(api('/admin/users/123/reset-password', {}), WorkFailure)
  assert.deepEqual(seen, ['GET /mall-api/cities', 'POST /mall-api/admin/users'])
})
test('纸票只允许读取票据、发放和作废，禁止越界请求', async () => {
  const seen: string[] = []
  const api = workApi(
    () => 'csrf',
    async (uri, options) => {
      seen.push(options!.method + ' ' + String(uri))
      return Response.json({ data: {} })
    }
  )
  const base = '/admin/paper-tickets'
  await api(base + '/options')
  await api(base + '/batches?page=1')
  await api(base + '?batch_id=b001')
  await api(base + '/batches', { quantity: 2 })
  await api(base + '/t123/void', { reason: '污损作废' })
  await assert.rejects(api(base + '/batches/b001/print'), WorkFailure)
  await assert.rejects(api(base + '/../users'), WorkFailure)
  await assert.rejects(api(base + '/options', {}), WorkFailure)
  await assert.rejects(api(base + '/batches', {}, 'PUT'), WorkFailure)
  assert.deepEqual(
    seen.map((v) => v.split(' ')[0]),
    ['GET', 'GET', 'GET', 'POST', 'POST']
  )
})

test('岗位分配预览区分部门审批、只读概览、员工申请和调度仓储', () => {
  assert.equal(dutyNames.city_lead, '城市负责人')
  assert.equal(dutyNames.observer, '业务查阅员')
  assert.deepEqual(officeAccess(['observer']), {
    board: true,
    office: false,
    reviewer: false,
    station: false,
    links: ['部门概览'],
  })
  assert.deepEqual(officeAccess(['unknown']).links, [])
  assert.equal(officeAccess(['city_lead']).reviewer, true)
  assert.equal(officeAccess(['city_lead']).board, true)
  assert.equal(officeAccess(['employee']).reviewer, false)
  assert.equal(officeAccess(['dispatcher']).station, true)
  assert.deepEqual(officeAccess(['channel']).links, ['发起申请', '我的申请', '待补件', '城市与渠道'])
  assert.equal(officeAccess(['warehouse']).reviewer, false)
  assert.deepEqual(officeAccess(['finance', 'observer']).links, [
    '发起申请',
    '我的申请',
    '待补件',
    '待我审批',
    '我已办理',
    '部门概览',
  ])
})
