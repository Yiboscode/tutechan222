// One iteration writes one approval and one fulfilled delivery, using the actual HTTP service.
import http from 'k6/http'
import { check, fail } from 'k6'
import { SharedArray } from 'k6/data'
import { Counter, Gauge } from 'k6/metrics'
import execution from 'k6/execution'

const port = Number(__ENV.LOCAL_MALL_PORT)
if (!Number.isInteger(port) || port < 1024 || port > 65535) throw Error('Local port required')
const origin = 'http://127.0.0.1:' + port + '/mall-api'
const staff = new SharedArray('independent teams', () => JSON.parse(open(__ENV.LY_FIXTURE)))
const smoke = __ENV.LY_SMOKE === '1'
if (staff.length !== 16) throw Error('Expected 16 teams')
const count = new Counter('work_pairs')
const activeTeams = new Gauge('active_teams')
const vus = smoke ? 1 : 16
const iterations = smoke ? 1 : 4
export const options = {
  summaryTrendStats: ['avg', 'med', 'max', 'p(90)', 'p(95)', 'p(99)'],
  scenarios: { teams: { executor: 'per-vu-iterations', vus, iterations, maxDuration: '70s' } },
  thresholds: {
    checks: [{ threshold: 'rate==1', abortOnFail: true }],
    http_req_failed: [{ threshold: 'rate==0', abortOnFail: true }],
    http_req_duration: ['p(95)<1500'],
    work_pairs: ['count==' + vus * iterations],
  },
  maxRedirects: 0,
  rps: 110,
}
export default function () {
  activeTeams.add(execution.instance.vusActive)
  const team = staff[__VU - 1]
  const id = (smoke ? 'trial' : 'pair') + '-' + __VU + '-' + __ITER
  function send(actor, label, path, body, valid) {
    const opts = {
      headers: { Authorization: 'Bearer ' + team[actor], 'Content-Type': 'application/json' },
      redirects: 0,
      tags: { name: label },
      timeout: '8s',
    }
    const res =
      body === null ? http.get(origin + path, opts) : http.post(origin + path, JSON.stringify(body), opts)
    let data,
      ok = false,
      reason = 'unreadable'
    try {
      data = res.json('data')
      reason = res.json('error.code') || 'unexpected result'
      ok = res.status === 200 && !!data && valid(data)
    } catch (_) {}
    if (!check(res, { [label]: () => ok }))
      fail(label + ' HTTP ' + res.status + ' ' + String(reason).slice(0, 40))
    return data
  }
  const inbox = '/work/applications'
  const application = send(
    'buyer',
    'new expense',
    inbox,
    {
      idempotency_key: 'submit-' + id,
      form: {
        kind: 'expenses',
        title: '配送物料报销',
        reason: '门店补充配送标签',
        category: '办公',
        invoice: 'local-' + id,
        payee: '本地验收',
        amount_cents: 117,
        date: team.date,
      },
    },
    (d) => d.version === 1 && d.stage === 'manager' && d.held_cents === 117
  )
  const detail = inbox + '/' + application.id
  send('manager', 'pending count', '/work/summary', null, (d) => d.pending === 1)
  send(
    'manager',
    'manager decision',
    detail + '/decision',
    { action: 'approve', version: 1 },
    (d) => d.stage === 'finance' && d.version === 2
  )
  send(
    'finance',
    'finance decision',
    detail + '/decision',
    { action: 'approve', version: 2 },
    (d) => d.status === 2 && d.version === 3
  )
  send(
    'buyer',
    'applicant history',
    detail,
    null,
    (d) => d.status === 2 && d.mine && d.history.length === 3 && d.held_cents === 0
  )

  const order = send(
    'buyer',
    'water checkout',
    '/water/orders',
    {
      product_id: team.product,
      address_id: team.address,
      quantity: 1,
      idempotency_key: 'water-' + id,
    },
    (d) => d.orders.length === 1 && !!d.orders[0].id
  ).orders[0].id
  const task = '/work/deliveries/' + order
  const base = '/orders/' + order
  send('buyer', 'simulated payment', base + '/sandbox-pay', {}, (d) => d.status === 'paid')
  send('store', 'store dispatch', '/store' + base + '/dispatch', {}, (d) => d.status === 'shipped')
  send('rider', 'rider accepts', task, { action: 'accept' }, (d) => d.phase === 'accepted')
  send(
    'warehouse',
    'warehouse loads',
    task,
    { action: 'load', version: 1, units: 1 },
    (d) => d.phase === 'loaded'
  )
  send('rider', 'rider departs', task, { action: 'depart', version: 2 }, (d) => d.phase === 'departed')
  send(
    'rider',
    'rider checks in',
    task,
    { action: 'checkin', version: 3, latitude: 29.117, longitude: 110.479, coord_system: 'gcj02' },
    (d) => d.phase === 'checked'
  )
  send(
    'rider',
    'rider signs',
    task,
    { action: 'sign', version: 4, receipt: '回单-' + id, returned_buckets: 1 },
    (d) => d.phase === 'signed'
  )
  send('buyer', 'customer receives', base + '/receive', {}, (d) => d.status === 'completed')
  count.add(1)
}

export function handleSummary(data) {
  const m = data.metrics
  const result = {
    mode: smoke ? 'team-smoke' : 'teams',
    seconds: data.state.testRunDurationMs / 1000,
    requests: m.http_reqs.values.count,
    rps: m.http_reqs.values.rate,
    p95_ms: m.http_req_duration.values['p(95)'],
    p99_ms: m.http_req_duration.values['p(99)'],
    max_ms: m.http_req_duration.values.max,
    p90_ms: m.http_req_duration.values['p(90)'],
    failure_rate: m.http_req_failed.values.rate,
    check_rate: m.checks.values.rate,
    cycles: m.work_pairs?.values.count || 0,
    peak_vus: m.active_teams.values.max,
  }
  return { stdout: JSON.stringify(result) + '\n', [__ENV.LY_REPORT]: JSON.stringify(result) }
}
