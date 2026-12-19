// Five minutes of mixed application outcomes. Only accepts an ephemeral loopback fixture.
import http from 'k6/http'
import { check, fail, sleep } from 'k6'
import { SharedArray } from 'k6/data'
import { Counter, Trend } from 'k6/metrics'
import exec from 'k6/execution'

const port = Number(__ENV.LOCAL_MALL_PORT)
if (!Number.isInteger(port) || port < 1024 || port > 65535) throw Error('Expected a loopback port')
const endpoint = 'http://127.0.0.1:' + port + '/mall-api/work/applications'
const staff = new SharedArray('office', () => JSON.parse(open(__ENV.LY_FIXTURE)))
const employees = Number(__ENV.LY_EMPLOYEES || 48)
if (![48, 96, 192].includes(employees) || staff.length !== employees ||
    new Set(staff.map((record) => record.employee)).size !== employees)
  throw Error('Expected one distinct employee per active workflow')
const smoke = __ENV.LY_SMOKE === '1'
const paths = ['approved', 'returned', 'withdrawn', 'rejected']
const completed = paths.map((label) => new Counter('case_' + label))
const stages = Object.fromEntries([
  'submit expense', 'idempotent replay', 'search pending', 'withdraw expense', 'reject expense',
  'return expense', 'correct expense', 'approve revised or original', 'final review',
  'pending after decision', 'verified final history',
].map(label => [label, new Trend('case_latency_' + label.replace(/ /g, '_'), true)]))
const early = new Trend('steady_early', true)
const late = new Trend('steady_late', true)
export const options = {
  ...(smoke
    ? { vus: 1, iterations: 4 }
    : {
        stages: [
          { duration: '15s', target: employees / 4 },
          { duration: '15s', target: employees },
          { duration: '240s', target: employees },
          { duration: '30s', target: 0 },
        ],
      }),
  maxRedirects: 0,
  rps: (160 * employees) / 48,
  summaryTrendStats: ['avg', 'med', 'max', 'p(90)', 'p(95)', 'p(99)'],
  thresholds: {
    checks: [{ threshold: 'rate==1', abortOnFail: true }],
    http_req_failed: [{ threshold: 'rate==0', abortOnFail: true }],
    http_req_duration: [{ threshold: 'p(95)<1500', abortOnFail: true, delayAbortEval: '15s' }],
  },
}
export default function () {
  const team = staff[__VU - 1]
  const token = (smoke ? 'local-sample-' : 'local-work-') + __VU + '-' + __ITER + '-end'
  const kind = (__VU + __ITER) % 4
  function call(actor, label, path, body, valid) {
    const headers = { Authorization: 'Bearer ' + team[actor], 'Content-Type': 'application/json' }
    const options = { headers, tags: { name: label }, redirects: 0, timeout: '10s' }
    const response =
      body === null ? http.get(endpoint + path, options) : http.post(endpoint + path, JSON.stringify(body), options)
    stages[label].add(response.timings.duration)
    const progress = exec.scenario.progress
    if (progress >= 0.12 && progress < 0.32) early.add(response.timings.duration)
    if (progress >= 0.68 && progress < 0.88) late.add(response.timings.duration)
    let data,
      ok = false,
      reason = 'response'
    try {
      data = response.json('data')
      reason = response.json('error.code') || 'unexpected state'
      ok = response.status === 200 && !!data && valid(data)
    } catch (_) {}
    if (!check(response, { [label]: () => ok }))
      fail(label + ' HTTP ' + response.status + ' ' + String(reason).slice(0, 45))
    return data
  }
  const form = {
    kind: 'expenses',
    title: '门店耗材 · ' + token,
    reason: '补充配送单和封签',
    category: '办公',
    invoice: 'INV-' + token,
    payee: '本地测试',
    date: team.date,
    amount_cents: 117,
  }
  const draft = { idempotency_key: token, form }
  const row = call(
    'employee',
    'submit expense',
    '',
    draft,
    (d) => !!d.id && d.stage === 'manager' && d.version === 1 && d.held_cents === 117
  )
  const detail = '/' + row.id
  const route = detail + '/decision'
  const query = '?tab=pending&q=' + encodeURIComponent(token)
  call('employee', 'idempotent replay', '', draft, (d) => d.id === row.id && d.version === 1)
  call('manager', 'search pending', query, null, (d) => d.length === 1 && d[0].id === row.id && d[0].can_review)
  let version = 1
  const finalStatus = [2, 2, 4, 3][kind]
  if (kind === 2 || kind === 3) {
    call(
      kind === 2 ? 'employee' : 'manager',
      kind === 2 ? 'withdraw expense' : 'reject expense',
      route,
      { action: kind === 2 ? 'withdraw' : 'reject', version: version++, note: '调整后重新申请' },
      (d) => d.status === finalStatus && d.held_cents === 0
    )
  } else {
    if (kind === 1) {
      call(
        'manager',
        'return expense',
        route,
        { action: 'return', version: version++, note: '请核对票面金额' },
        (d) => d.stage === 'revision' && d.held_cents === 0
      )
      call(
        'employee',
        'correct expense',
        route,
        { action: 'resubmit', version: version++, note: '已更正', form: { ...form, amount_cents: 129 } },
        (d) => d.stage === 'manager' && d.held_cents === 129
      )
    }
    call(
      'manager',
      'approve revised or original',
      route,
      { action: 'approve', version: version++ },
      (d) => d.status === 1 && d.stage === 'finance' && d.version === version
    )
    call(
      'finance',
      'final review',
      route,
      { action: 'approve', version: version++ },
      (d) => d.status === 2 && d.version === version && d.held_cents === 0
    )
  }
  call('manager', 'pending after decision', query, null, (d) => Array.isArray(d) && d.length === 0)
  call(
    'employee',
    'verified final history',
    detail,
    null,
    (d) =>
      d.mine &&
      d.version === version &&
      d.held_cents === 0 &&
      d.history.length === version &&
      d.status === finalStatus &&
      d.amount_cents === (kind === 1 ? 129 : 117)
  )
  completed[kind].add(1)
  sleep(0.5)
}
export function handleSummary(data) {
  const m = data.metrics
  const counts = Object.fromEntries(paths.map((key) => [key, m['case_' + key]?.values.count || 0]))
  const result = {
    mode: smoke ? 'office-smoke' : 'office',
    employees,
    seconds: data.state.testRunDurationMs / 1000,
    peak_vus: smoke ? 1 : m.vus.values.max,
    requests: m.http_reqs.values.count,
    rps: m.http_reqs.values.rate,
    checks: m.checks.values.passes,
    p95_ms: m.http_req_duration.values['p(95)'],
    p99_ms: m.http_req_duration.values['p(99)'],
    max_ms: m.http_req_duration.values.max,
    early_ms: m.steady_early?.values['p(95)'] || 0,
    late_ms: m.steady_late?.values['p(95)'] || 0,
    failure_rate: m.http_req_failed.values.rate,
    check_rate: m.checks.values.rate,
    cycles: Object.values(counts).reduce((n, x) => n + x, 0),
    outcomes: counts,
    stages_ms: Object.fromEntries(Object.keys(stages).map(label => {
      const v = m['case_latency_' + label.replace(/ /g, '_')].values
      return [label, { med: v.med, p95: v['p(95)'], p99: v['p(99)'], max: v.max }]
    })),
  }
  return { stdout: JSON.stringify(result) + '\n', [__ENV.LY_REPORT]: JSON.stringify(result) }
}
