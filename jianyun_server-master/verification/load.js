import http from 'k6/http'
import { check, sleep, fail } from 'k6'
import { SharedArray } from 'k6/data'
import { Counter } from 'k6/metrics'

const port = Number(__ENV.LOCAL_MALL_PORT)
if (!Number.isInteger(port) || port < 1024 || port > 65535) throw new Error('Isolated local port required')
const origin = 'http://127.0.0.1:' + port + '/mall-api'
const smoke = __ENV.LY_SMOKE === '1'
const people = new SharedArray('test staff and shoppers', () => JSON.parse(open(__ENV.LY_FIXTURE)))
if (people.length !== 24 || new Set(people.map((u) => u.token)).size !== 24)
  throw new Error('24 separate accounts required')
const checkouts = new Counter('checkout_cycles')
export const options = {
  summaryTrendStats: ['avg', 'med', 'max', 'p(90)', 'p(95)', 'p(99)'],
  ...(smoke
    ? { vus: 1, iterations: 1 }
    : {
        stages: [
          { duration: '5s', target: 6 },
          { duration: '7s', target: 24 },
          { duration: '20s', target: 24 },
          { duration: '6s', target: 0 },
        ],
      }),
  maxRedirects: 0,
  rps: 180,
  noCookiesReset: false,
  thresholds: {
    checks: [{ threshold: 'rate==1', abortOnFail: true }],
    http_req_failed: [{ threshold: 'rate==0', abortOnFail: true }],
    http_req_duration: [{ threshold: 'p(95)<1500', abortOnFail: true, delayAbortEval: '10s' }],
    checkout_cycles: ['count>0'],
  },
}

export default function () {
  const u = people[__VU - 1]
  const headers = { 'Content-Type': 'application/json', Authorization: 'Bearer ' + u.token }
  const request = (name, path, body, valid) => {
    const p = { headers, tags: { name }, redirects: 0, timeout: '5s' }
    const res = body ? http.post(origin + path, JSON.stringify(body), p) : http.get(origin + path, p)
    let data
    try {
      data = res.json('data')
    } catch (_) {}
    if (!check(res, { [name]: (r) => r.status === 200 && data != null && valid(data) }))
      fail(name + ' did not satisfy its contract')
    return data
  }
  request('catalog', '/catalog/products', null, (d) => d.items.length >= 2)
  request('me', '/work/me', null, (d) => d.id === u.actor)
  request('mine', '/work/applications?tab=mine', null, (d) => Array.isArray(d))
  const draft = {
    address_id: u.address,
    items: [{ product_id: u.product, quantity: 1 }],
    idempotency_key: (smoke ? 'smoke-' : 'main-') + __VU + '-' + __ITER + '-order',
  }
  const quote = request(
    'settlement',
    '/orders/settlement?kind=goods',
    draft,
    (d) => d.total_cents === 6800 && d.quantity === 1 && d.quote_hash.length === 64
  )
  draft.quote_hash = quote.quote_hash
  const order = request(
    'checkout',
    '/orders',
    draft,
    (d) => d.orders.length === 1 && d.total_cents === 6800
  ).orders[0]
  request('replay', '/orders', draft, (d) => d.orders[0].id === order.id)
  request('cancel', '/orders/' + order.id + '/cancel', {}, (d) => d.status === 'cancelled')
  checkouts.add(1)
  sleep(0.35)
}

export function handleSummary(data) {
  const metrics = data.metrics
  const output = {
    mode: smoke ? 'smoke' : 'mixed',
    seconds: data.state.testRunDurationMs / 1000,
    requests: metrics.http_reqs.values.count,
    rps: metrics.http_reqs.values.rate,
    p95_ms: metrics.http_req_duration.values['p(95)'],
    p99_ms: metrics.http_req_duration.values['p(99)'],
    max_ms: metrics.http_req_duration.values.max,
    p90_ms: metrics.http_req_duration.values['p(90)'],
    failure_rate: metrics.http_req_failed.values.rate,
    check_rate: metrics.checks.values.rate,
    cycles: metrics.checkout_cycles ? metrics.checkout_cycles.values.count : 0,
    peak_vus: smoke ? 1 : metrics.vus.values.max,
  }
  return { stdout: JSON.stringify(output) + '\n', [__ENV.LY_REPORT]: JSON.stringify(output) }
}
