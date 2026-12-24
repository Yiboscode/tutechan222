/**
 * Read rendered data and layout from the local WeChat project opened with the CLI auto port.
 * For the isolated simulator copy only. No upload or backend access.
 */
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { pathToFileURL } = require('node:url')

// WorkState is a custom component. The page's own data contains a prop reference,
// so inspect the child's rendered text as well as the visible retry controls.
const merchantEntry = 'work/merchant-apply'
function merchantStateSelector(wxml) {
  assert.match(wxml, /<work-state\s[^>]*?class="qa-member-state /, 'Missing merchant login state')
  // s-layout and work-state share a compiled class. The test copy identifies
  // the exact component on which the Mini Program >>> selector can operate.
  return '.qa-member-state'
}
function merchantLoginRequired(label) {
  return label?.route === 'pages/liyun-work/merchant-apply' &&
    label?.message === '请先连接业务后台并登录会员账号' && label.width > 0 && label.height > 0
}
function renderedGate(selector) {
  const pages = getCurrentPages()
  const page = pages[pages.length - 1]
  if (page?.route !== 'pages/liyun-work/merchant-apply') return null
  return new Promise(resolve => {
    const timer = setTimeout(() => resolve(null), 4000)
    const child = page.selectComponent(selector)
    const render = (info) => {
      clearTimeout(timer)
      const values = Object.values(child?.data || {})
      resolve({
        route: page.route,
        message: info?.dataset?.qaMessage || values.find(x => typeof x === 'string' && x.includes('会员账号')),
        width: info?.width, height: info?.height,
      })
    }
    wx.createSelectorQuery().in(page).select(selector + ' >>> .strong').boundingClientRect(info => {
      if (info || !child) return render(info)
      wx.createSelectorQuery().in(child).select('.strong').boundingClientRect(render).exec()
    }).exec()
  })
}

// Run the actual offline shop model with its own in-memory storage. The simulator
// sees only these values while looking at the populated screens. No test order,
// address or cart is written to the operator's persistent storage.
async function makeShopFixture() {
  const source = path.resolve(__dirname, '../../liyun-miniapp/mock/shop.js')
  const { createShop } = await import(pathToFileURL(source).href)
  const values = new Map()
  const shop = createShop({
    get: (key) => structuredClone(values.get(key)),
    set: (key, value) => values.set(key, structuredClone(value)),
  })
  const product = {
    id: 'berry-tea',
    name: '张家界莓茶 · 联调样品',
    price: 3680,
    originalPrice: 4500,
    stock: 10,
    type: 'physical',
    specs: ['清香型 100g'],
  }
  const address = { name: '顾客甲', phone: '00000000000', detail: '永定区模拟收货点' }
  shop.add(product, undefined, 2)
  const draft = shop.startCheckout()
  assert.equal(draft.amount, 7360)
  assert.equal(draft.discount, 1640)
  const beforePayment = Object.fromEntries(values)
  const order = shop.submit(draft.id, { address, payment: 'wechat', note: '验货后请签收' })
  assert.equal(order.status, 'processing')
  assert.equal(shop.cart().length, 0)
  return {
    id: order.id,
    product: product.name,
    snapshot: {
      ...beforePayment,
      'liyun:shop-orders': shop.orders(),
      'liyun:shop-login': true,
      'liyun:selected-address': address,
      'liyun:weapp-qa-marker': order.id,
    },
  }
}

async function checkFilledShop(mp, navigate, loaded, inspect, reports, scoped) {
  const { id, product, snapshot } = await makeShopFixture()
  const usesSnapshot = () =>
    mp.evaluate(function (expected, marker) {
      return wx.getStorageSync(marker) === expected
    }, id, scoped('liyun:weapp-qa-marker'))
  assert.equal(await usesSnapshot(), false)
  try {
    await mp.mockWxMethod(
      'getStorageSync',
      function (key, values) {
        return values && Object.prototype.hasOwnProperty.call(values, key) ? values[key] : ''
      },
      Object.fromEntries(Object.entries(snapshot).map(([k, val]) => [scoped(k), val]))
    )
    assert.equal(await usesSnapshot(), true, 'Temporary shop fixture was not bound to the simulator')
    const pages = [
      ['cart', '.cart-item', '', ['36.8', '73.6']],
      [
        'checkout',
        '.checkout-line',
        '?id=' + id,
        ['永定区模拟收货点', '微信支付', '73.6', '16.4'],
      ],
      ['orders', '.order-item', '', ['73.6', '待发货／待消费']],
      ['order-detail', '.detail-line', '?id=' + id, [id, '73.6', '微信支付', '模拟付款成功', '验货后请签收']],
    ]
    for (const [page, selector, params, words] of pages) {
      const route = 'pages/liyun-shop/flow/' + page
      assert.equal(await navigate('/' + route + params), 'reLaunch:ok')
      const rendered = await loaded(route, [product, ...words])
      assert.doesNotMatch(JSON.stringify(rendered.data), /支付宝|alipay/i, page + ' should only offer WeChat Pay')
      let box
      const end = Date.now() + 4500
      do {
        box = await inspect(selector)
        if (box?.width > 0 && box?.height > 0) break
        await new Promise((r) => setTimeout(r, 200))
      } while (Date.now() < end)
      assert.ok(box?.width > 0 && box?.height > 0, page)
      console.log('PASS Populated offline shop', page, 'amount and page data', Math.round(box.width))
      reports.push({ key: 'populated-' + page, path: route, ok: true, rect: box, populated: true })
    }
  } finally {
    await mp.restoreWxMethod('getStorageSync')
    assert.equal(await usesSnapshot(), false, 'Temporary shop fixture was not removed')
    console.log('Verified simulator storage reads restored')
  }
}
async function check(mp, scoped) {
  // Serializing inside evaluate avoids an IDE 1.x error on nested Vue page data.
  const inspect = async (selector) =>
    mp.evaluate(function (s) {
      return new Promise((resolve) => {
        const pages = getCurrentPages(),
          p = pages[pages.length - 1]
        const timer = setTimeout(() => resolve(null), 2800)
        const query = wx.createSelectorQuery().in(p)
        query
          .select(s)
          .boundingClientRect((info) => {
            clearTimeout(timer)
            resolve(info ? { width: info.width, height: info.height, top: info.top } : null)
          })
          .exec()
      })
    }, selector)
  const data = async () =>
    JSON.parse(
      await mp.evaluate(function () {
        const pages = getCurrentPages(),
          p = pages[pages.length - 1]
        return JSON.stringify({ path: p.route, data: p.data })
      })
    )
  async function loaded(expected, words) {
    const deadline = Date.now() + 10000
    let d
    while (Date.now() < deadline) {
      d = await data()
      const s = JSON.stringify(d.data)
      if (d.path === expected && words.every((w) => s.includes(w))) return d
      await new Promise((r) => setTimeout(r, 200))
    }
    console.log('route', d.path, 'matches', words)
    throw Error('Expected ' + expected + ' with ' + words)
  }
  const navigate = async (path) =>
    mp.evaluate(function (url) {
      return new Promise((resolve) => wx.reLaunch({ url, complete: (res) => resolve(res.errMsg) }))
    }, path)

  const first = await navigate('/pages/liyun-work/index')
  assert.equal(first, 'reLaunch:ok')
  await loaded('pages/liyun-work/index', ['骑手配送'])
  const previous = await mp.evaluate(function (key) {
    return wx.getStorageSync(key) || ''
  }, scoped('liyun.work.actor.v1'))
  try {
    const entries = [
      ['', 'pages/liyun-work/index', '.tile', ['骑手配送']],
      ['rider', 'pages/liyun-work/delivery', '.task', ['待接单']],
      ['route', 'pages/liyun-work/route', '.stop-card', ['滨河公寓']],
      ['board', 'pages/liyun-work/board', '.breakdown', ['请假']],
      ['counter', 'pages/liyun-work/counter', '.input', ['纸票']],
      ['station', 'pages/liyun-work/delivery', '.task', ['待派单']],
      ['approval', 'pages/liyun-work/approval', '.search', ['年假申请']],
      ['apply', 'pages/liyun-work/apply', '.kind', ['请假']],
      ['store', 'pages/liyun-water/workbench', '.workbench-hero', []],
      ['merchant', 'pages/liyun-water/business', '.business-hero', []],
      ['channel', 'pages/liyun-account/extra/channel', '.workbench-title', []],
      ['manage', 'pages/liyun-water/workbench', '.workbench-hero', []],
    ]
    const reports = []
    for (const [key, target, selector, words] of entries) {
      const result = await navigate('/pages/liyun-work/index' + (key ? '?go=' + key : ''))
      assert.equal(result, 'reLaunch:ok', key + ' ' + result)
      try {
        const d = await loaded(target, words)
        let box
        const end = Date.now() + 4000
        do {
          box = await inspect(selector)
          if (box && box.width && box.height) break
          await new Promise((r) => setTimeout(r, 220))
        } while (Date.now() < end)
        const ok = !!(box && box.width && box.height)
        console.log(
          ok ? 'PASS' : 'NO BOX',
          key || 'hub',
          d.path,
          Object.keys(d.data).length,
          box ? box.width : ''
        )
        reports.push({ key: key || 'index', path: d.path, ok, rect: box })
        await mp.evaluate(function () {
          return new Promise((resolve) => wx.nextTick(() => resolve(true)))
        })
        if (key && key !== 'manage') {
          const result = await navigate('/pages/liyun-account/profile')
          assert.equal(result, 'reLaunch:ok', result)
          await loaded('pages/liyun-account/profile', ['骑手配送'])
        }
      } catch (e) {
        console.log('ERROR', key, e.message)
      }
    }
    await navigate('/pages/liyun-account/profile')
    await loaded('pages/liyun-account/profile', ['骑手配送'])
    assert.equal(reports.filter((r) => r.ok).length, entries.length)
    // The three other legacy routes (channel, store and merchant) were already opened above.
    // Order detail and checkout use explicit nonexistent keys for the empty state, never overwriting
    // a user's local order or cart. No user session, orders or address values leave the simulator.
    // The Mini Program selector engine uses classes for custom components, not tag names.
    const deskWxml = fs.readFileSync('pages/liyun-account/extra/promotion.wxml', 'utf8')
    const deskClass = deskWxml.match(/<promo-desk [^>]*?class="([\w-]+)/)
    assert.ok(deskClass, 'Missing promotion desk component')
    const codeFrame = '.' + deskClass[1] + ' >>> .code-frame'
    const homeWxml = fs.readFileSync('pages/liyun-shop/home.wxml', 'utf8')
    const shelfClass = homeWxml.match(/<home-videos [^>]*?class="([\w-]+)/)
    assert.ok(shelfClass, 'Missing home video component')
    const videoScope = '.' + shelfClass[1] + ' >>> '
    const tabs = JSON.parse(fs.readFileSync('app.json', 'utf8')).tabBar
    assert.equal(tabs.position || 'bottom', 'bottom')
    assert.deepEqual(tabs.list.map(item => item.text), ['首页', '订水商城', '臻品商城', '会员中心', '我的'])
    const merchantState = merchantStateSelector(fs.readFileSync('pages/liyun-' + merchantEntry + '.wxml', 'utf8'))
    const screens = [
      ['work/mine', '.personal'],
      ['work/manage', '.headline'],
      ['work/customer', '.account-bar'],
      ['work/orders', '.headline', '?kind=channel'],
      ['account/extra/promo-report', '.report-banner'],
      ['shop/home', '.reference-search'],
      ['shop/water-shop', '.water-packaging'],
      ['shop/market', '.ly-catalog'],
      ['shop/catalog', '.ly-catalog'],
      ['shop/source', '.source-page'],
      ['shop/flow/specialties', '.specialty-home'],
      ['shop/flow/product', '.product-info', '?id=berry-tea'],
      ['shop/flow/search', '.search-field'],
      ['shop/flow/reviews', '.ly-page', '?id=berry-tea'],
      ['shop/flow/cart', '.ly-cart'],
      ['shop/flow/checkout', '.ly-with-dock', '?id=qa-missing-draft'],
      ['shop/flow/orders', '.orders-toolbar'],
      ['shop/flow/order-detail', '.ly-with-dock', '?id=qa-missing-order'],
      ['shop/flow/aftersale', '.aftersale-page'],
      ['account/profile', '.profile-hero'],
      ['account/membership', '.member-reference'],
      ['account/extra/addresses', '.addresses-reference'],
      ['account/extra/assets', '.assets-reference'],
      ['account/extra/promotion', '.promotion-reference', '?view=recruit'],
      ['account/extra/promotion', '.promotion-reference', '?view=referrals'],
      ['account/extra/promotion', codeFrame],
      ['account/extra/promotion', codeFrame, '?type=referral'],
      ['account/extra/promotion', codeFrame, '?type=company'],
      ['account/extra/rewards', '.rewards-reference'],
      ['account/extra/settings', '.settings-reference'],
      ['water/tickets', '.reference-nav'],
      ['water/community', '.community-hero'],
      ['services/support', '.support-intro'],
      [merchantEntry, merchantState + ' >>> .dock'],
    ]
    for (const [entry, selector, suffix = ''] of screens) {
      const route = 'pages/liyun-' + entry
      const result = await navigate('/' + route + suffix)
      assert.equal(result, 'reLaunch:ok', route + ' ' + result)
      if (suffix.startsWith('?id=qa-missing-')) {
        assert.equal(await inspect(entry.endsWith('checkout') ? '.checkout-line' : '.detail-line'), null)
      }
      const end = Date.now() + 5500
      let box
      do {
        const current = await mp.evaluate(function () {
          const stack = getCurrentPages()
          return stack[stack.length - 1]?.route || ''
        })
        if (current === route) box = await inspect(selector)
        if (box?.width > 0 && box?.height > 0) break
        await new Promise((resolve) => setTimeout(resolve, 200))
      } while (Date.now() < end)
      const ok = !!(box?.width > 0 && box?.height > 0)
      const gated = entry === merchantEntry
      if (entry === 'shop/home') {
        const shelf = await mp.evaluate(function (scope) {
          return new Promise(resolve => {
            const current = getCurrentPages()
            const q = wx.createSelectorQuery().in(current[current.length - 1])
            q.select('.specialty-entry').boundingClientRect()
            q.selectAll(scope + '.video-filter').boundingClientRect()
            q.selectAll(scope + '.video-card').boundingClientRect()
            q.exec(([store, filters, cards]) => resolve({store, filters, cards}))
          })
        }, videoScope)
        assert.equal(shelf.filters.length, 2, 'Both video categories must be visible')
        assert.equal(shelf.cards.length, 10, 'Expected all ten home video entries')
        assert.ok(shelf.filters.every(f => f.top >= shelf.store.bottom && f.bottom <= shelf.cards[0].top))
        assert.ok(shelf.cards.every((r, i, a) => r.height > 0 && r.width > 0 && (!i || r.top >= a[i-1].bottom)))
        console.log('PASS Home video layout: 2 filters above 10 non-overlapping videos')
      }
      if (gated) {
        let label
        const until = Date.now() + 10000
        do {
          label = await mp.evaluate(renderedGate, merchantState)
          if (merchantLoginRequired(label)) break
          await new Promise(resolve => setTimeout(resolve, 250))
        } while (Date.now() < until)
        console.log('IDE member gate', ok, JSON.stringify(label))
        assert.ok(merchantLoginRequired(label), 'Expected visible member login prompt: ' + JSON.stringify(label))
        assert.equal(await inspect('.input'), null, 'Merchant form fields visible in offline preview')
        assert.equal(await inspect('.headline'), null, 'Merchant form visible in offline preview')
      }
      console.log(ok ? 'PASS' : 'NO BOX', entry, selector, ok ? Math.round(box.width) : 0)
      reports.push({ key: entry + suffix, path: route, ok, rect: box, gated, empty: suffix.startsWith('?id=qa-missing-') })
    }
    assert.equal(reports.filter((r) => r.ok).length, entries.length + screens.length)
    const app = JSON.parse(fs.readFileSync('app.json', 'utf8'))
    const registered = [...app.pages, ...app.subPackages.flatMap(group => group.pages.map(route => group.root + '/' + route))]
    assert.deepEqual([...new Set(reports.map(row => row.path))].sort(), registered.sort())
    assert.equal(reports.filter(row => row.gated).length, 1)
    console.log('PASS All', registered.length, 'registered routes have visible content, including one member login prompt')
    await checkFilledShop(mp, navigate, loaded, inspect, reports, scoped)
    assert.equal(reports.filter((r) => r.populated && r.ok).length, 4)
    const target = path.resolve(__dirname, '../target')
    fs.mkdirSync(target, { recursive: true })
    fs.writeFileSync(path.join(target, 'wechat-walk.json'), JSON.stringify(reports, null, 2))
  } finally {
    await mp.evaluate(function (actor, key) {
      if (actor) wx.setStorageSync(key, actor)
      else wx.removeStorageSync(key)
      return 'restored'
    }, previous, scoped('liyun.work.actor.v1'))
  }
}
async function main() {
  const { key: scoped, cleanup } = require('./simulator-guard.cjs')
  const automator = require('miniprogram-automator')
  const t = setTimeout(() => {
    console.error('WeChat simulator timed out')
    process.exit(3)
  }, 720000)
  const port = Number(process.env.LOCAL_AUTO_PORT || 9420)
  assert.ok(port > 1024 && port < 65536)
  const mp = await automator.connect({ wsEndpoint: 'ws://127.0.0.1:' + port })
  let exceptions = 0
  mp.on('exception', () => {
    exceptions++
  })
  try {
    // The auto socket can be available before the first page has finished attaching.
    const until = Date.now() + 150000
    let ready = false
    while (!ready && Date.now() < until) {
      try {
        ready = await mp.evaluate(function () {
          const pages = getCurrentPages()
          return !!(getApp() && pages.length && pages[pages.length - 1].route)
        })
      } catch (e) {
        console.log('IDE waiting for first page', String(e.message).slice(0, 90))
      }
      if (!ready) await new Promise(resolve => setTimeout(resolve, 600))
    }
    assert.ok(ready, 'Simulator could not attach to the first page')
    console.log('IDE first page ready')
    await check(mp, scoped)
    assert.equal(exceptions, 0, 'Unexpected page exceptions')
  } finally {
    try { await cleanup(mp) } finally { mp.disconnect(); clearTimeout(t) }
  }
}
module.exports = { merchantStateSelector, merchantLoginRequired }
if (require.main === module) {
  main()
    .then(() => process.exit(0))
    .catch((e) => {
      console.error(String(e.stack || e.message).slice(0, 850))
      process.exit(1)
    })
}
