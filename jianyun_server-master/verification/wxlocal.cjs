/** Real HTTPS requests in WeChat developer tools, against the short-lived local fixture only. */
const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')
const automator = require('miniprogram-automator')
const endpoint = process.env.LOCAL_MALL_URL
const port = Number(process.env.LOCAL_AUTO_PORT)
const password = fs.readFileSync(0, 'utf8')
assert.ok(/^https:\/\/127\.0\.0\.1:\d+\/mall-api$/.test(endpoint) && port > 1024 && port < 65536)
const { key: scoped, cleanup } = require('./simulator-guard.cjs')
const pause = (t) => new Promise((r) => setTimeout(r, t))
const end = setTimeout(() => {
  console.error('IDE timed out')
  process.exit(2)
}, 570000)
async function connect() {
  const limit = Date.now() + 20000
  let last = ''
  while (Date.now() < limit) {
    try {
      return await automator.connect({ wsEndpoint: 'ws://127.0.0.1:' + port })
    } catch (e) {
      const message = String(e.message).slice(0, 220)
      if (message !== last) console.log('IDE handshake', message)
      last = message
      await pause(900)
    }
  }
  throw Error('Local WeChat IDE did not start an automation session')
}
async function run() {
  const mp = await connect()
  const report = []
  const errors = []
  mp.on('exception', (e) => errors.push(String(e.message).slice(0, 105)))
  const select = (selector) =>
    mp.evaluate(function (selector) {
      return new Promise((resolve) => {
        const stack = getCurrentPages(),
          p = stack[stack.length - 1]
        if (!p) return resolve(null)
        const t = setTimeout(() => resolve(null), 2300)
        wx.createSelectorQuery()
          .in(p)
          .select(selector)
          .boundingClientRect((rect) => {
            clearTimeout(t)
            resolve(rect ? { width: rect.width, height: rect.height } : null)
          })
          .exec()
      })
    }, selector)
  const open = (url) =>
    mp.evaluate(function (url) {
      return new Promise((resolve) => wx.reLaunch({ url, complete: (r) => resolve(r.errMsg) }))
    }, url)
  const data = async () =>
    JSON.parse(
      await mp.evaluate(function () {
        const all = getCurrentPages(),
          p = all[all.length - 1]
        return JSON.stringify({ route: p?.route, display: p?.data })
      })
    )
  async function visible(name, route, word, selector) {
    const expected = route.startsWith('pages/') ? route : 'pages/liyun-work/' + route
    const limit = Date.now() + 18000
    let d
    while (Date.now() < limit) {
      d = await data()
      if (d.route === expected && JSON.stringify(d.display).includes(word)) {
        const box = await select(selector)
        if (box?.height > 0 && box.width > 0) {
          console.log('PASS', name, route, Math.round(box.width))
          report.push({ name, route, box })
          return
        }
      }
      await pause(240)
    }
    const warnings = JSON.stringify(d?.display || {}).match(
      /[^"\\]{0,12}(?:失败|登录|权限|异常|业务后台|服务|错误|未连接)[^"\\]{0,22}/g
    )
    throw Error(
      'Missing ' + name + ' on ' + d?.route + ' ' + JSON.stringify(warnings?.slice(0, 4)) + ' ' + errors.join(',')
    )
  }
  const session = scoped('liyun.work.session.v1:' + endpoint)
  const label = scoped('liyun.work.label.v1')
  let previous
  try {
    const bootLimit = Date.now() + 150000
    while (Date.now() < bootLimit) {
      try {
        if (
          (await mp.evaluate(function () {
            return getApp() ? 'ready' : 'waiting'
          })) === 'ready'
        )
          break
      } catch {}
      await pause(400)
    }
    previous = await mp.evaluate(function (label) {
      return JSON.stringify(wx.getStorageSync(label) || null)
    }, label)
    const login = async (actor) => {
      const result = await mp.evaluate(
        function (url, username, password, key) {
          return new Promise((resolve) =>
            wx.request({
              url: url + '/auth/login',
              method: 'POST',
              timeout: 10000,
              data: { username, password, client: 'bearer' },
              success: (r) => {
                if (!r.data?.data?.token) return resolve('http ' + r.statusCode + ' ' + r.data?.error?.code)
                wx.setStorageSync(key, r.data.data.token)
                resolve('ok')
              },
              fail: (e) => resolve(e.errMsg),
            })
          )
        },
        endpoint,
        actor,
        password,
        session
      )
      if (result !== 'ok') throw Error('Local HTTPS login failed ' + result)
    }
    await login('rider2')
    assert.equal(await open('/pages/liyun-work/delivery?tab=mine'), 'reLaunch:ok')
    await visible('rider2 delivery?tab=mine', 'delivery', '待签收', '.task')
    // The fixture synthesizes WXML touch/input events in the simulator's own realm.
    async function event(name, type = 'tap', point = null) {
      const result = await mp.evaluate(function (json) {
        return getApp().testWorkEvent(json)
      }, JSON.stringify({ name, type, point }))
      console.log('IDE work event', name, String(result).slice(0, 110))
      assert.equal(result, 'ok', name + ' ' + result)
      await pause(210)
    }
    await event('sign')
    await visible('rider2 receipt', 'delivery', '', '.sheet')
    await event('signer', 'input')
    await pause(650)
    await event('enable')
    let rect
    const renderedBy = Date.now() + 8000
    do {
      await pause(280)
      rect = await select('.r >>> #receiptPad')
    } while (!rect?.width && Date.now() < renderedBy)
    if (!rect?.width) throw Error('Signature canvas not rendered')
    assert.ok((await select('.r >>> .guide'))?.height, 'Missing signature prompt')
    await pause(1100)
    console.log('IDE receipt canvas', Math.round(rect.width), Math.round(rect.height))
    await event('start', 'touchstart', [22, 70])
    for (const point of [
      [36, 40],
      [59, 85],
      [82, 30],
      [99, 68],
      [163, 60],
    ])
      await event('move', 'touchmove', point)
    await event('end', 'touchend')
    const drawnBy = Date.now() + 4500
    let prompt
    do {
      await pause(280)
      prompt = await select('.r >>> .guide')
    } while (prompt && Date.now() < drawnBy)
    if (prompt) {
      const log = await mp.evaluate(function () {
        const pages = getCurrentPages()
        const pad = pages[pages.length - 1].selectComponent('.r')
        return JSON.stringify([getApp().qaTrace || [], Object.entries(pad.data).filter(([k, v]) => typeof v === 'boolean')])
      })
      console.log('IDE local canvas', log)
    }
    assert.equal(prompt, null, 'No strokes. IDE errors ' + errors.join(', '))
    await event('confirm')
    await visible('rider2 signed', 'delivery', '已送达', '.task')
    const tasks = [
      ['demo_user', 'customer?tab=water', 'customer', '森林山泉', '.offer'],
      ['demo_user', 'customer?tab=goods', 'customer', '张家界莓茶', '.offer'],
      ['demo_user', 'merchant-apply', 'merchant-apply', '我的入驻申请', '.headline'],
      ['manager', 'index', 'index', '待我审批', '.queue'],
      ['manager', 'approval', 'approval', '家庭事务', '.search'],
      ['city_lead', 'approval', 'approval', '家庭事务', '.review-card'],
      ['observer', 'index', 'index', '部门概览', '.action-row'],
      ['observer', 'board', 'board', '请假', '.breakdown'],
      ['demo_rider', 'index', 'index', '待接单', '.queue'],
      ['demo_rider', 'delivery', 'delivery', '永定社区服务站', '.task'],
      ['demo_rider', 'route', 'route', '澧水花园', '.stop-card'],
      ['demo_rider', 'mine', 'mine', '配送路线', '.my-stats'],
      ['dispatcher', 'delivery?station=1', 'delivery', '永定社区服务站', '.task'],
      ['warehouse', 'delivery?station=1', 'delivery', '永定社区服务站', '.task'],
      ['warehouse', 'delivery?station=1&filter=accepted', 'delivery', '待装车', '.task'],
      ['demo_admin', 'manage', 'manage', '', '.input'],
      ['employee', 'apply', 'apply', '请假', '.kind'],
      ['finance', 'approval', 'approval', '物料报销', '.search'],
      ['demo_store', 'counter', 'counter', '纸票二维码', '.input'],
      ['demo_store', 'orders?kind=store', 'orders', '森林山泉', '.pair'],
      ['demo_merchant', 'orders?kind=merchant', 'orders', '张家界莓茶', '.pair'],
      ['demo_referrer', 'orders?kind=channel', 'orders', '', '.pair'],
    ]
    for (const [actor, target, route, word, selector] of tasks) {
      let step = 'login'
      try {
        await login(actor)
        step = 'navigate'
        assert.equal(await open('/pages/liyun-work/' + target), 'reLaunch:ok')
        await pause(350)
        step = 'render'
        await visible(actor + ' ' + target, route, word, selector)
      } catch (e) {
        throw Error(actor + ' ' + step + ' ' + target + ' ' + String(e.message))
      }
    }
    // Cover the main tabs and the work subpackage with the same isolated member.
    // Check actual server products and member services without placing an order.
    await login('demo_user')
    for (const [url, word, selector] of [
      ['pages/liyun-shop/home', '', '.online-picks .featured-card'],
      ['pages/liyun-account/membership', '', '.member-live .member-status'],
      ['pages/liyun-work/customer?tab=goods&query=' + encodeURIComponent('莓茶'), '莓茶', '.offer .product-link'],
      ['pages/liyun-work/customer?tab=ticket', '森林山泉', '.offer'],
      ['pages/liyun-services/support', '自助服务', '.online-support .service-link'],
    ]) {
      const route = url.split('?')[0]
      assert.equal(await open('/' + url), 'reLaunch:ok')
      await visible('member ' + selector, route, word, selector)
    }
    // Auto-answer only the simulator's native confirmation dialog. All requests go to the local Java API.
    await mp.mockWxMethod('showModal', { errMsg: 'showModal:ok', confirm: true, cancel: false })
    try {
      for (const [actor, status] of [
        ['manager', '待人事复核'],
        ['hr_staff', '已通过'],
      ]) {
        await login(actor)
        assert.equal(await open('/pages/liyun-work/approval?tab=pending'), 'reLaunch:ok')
        await visible(actor + ' queue', 'approval', '家庭事务', '.search')
        await event('openLeave')
        await visible(actor + ' detail', 'approval', '已完成当日工作交接', '.dock')
        await event('opinion', 'input')
        await visible(actor + ' opinion', 'approval', '本机微信复核', '.area')
        await event('approve')
        await visible(actor + ' decided', 'approval', status, '.timeline')
      }
    } finally {
      await mp.restoreWxMethod('showModal')
    }
    await login('employee')
    assert.equal(await open('/pages/liyun-work/approval?tab=mine'), 'reLaunch:ok')
    await visible('employee leave list', 'approval', '家庭事务', '.search')
    await event('openLeave')
    await visible('employee approved', 'approval', '已通过', '.timeline')
    const employeeHistory = JSON.stringify((await data()).display)
    assert.equal(employeeHistory.split('本机微信复核').length - 1, 2)
    assert.deepEqual(errors, [])
  } finally {
    try {
      // DevTools 1.06 rejects objects constructed in App.callFunction's different JS realm.
      // Let the runtime construct the object, then verify the stored value independently.
      await mp.callWxMethod('removeStorageSync', session)
      if (previous) {
        const old = JSON.parse(previous)
        if (old) await mp.callWxMethod('setStorageSync', label, old)
        else await mp.callWxMethod('removeStorageSync', label)
      }
      const restored = await mp.evaluate(
        function (key, previous, label) {
          try {
            if (wx.getStorageSync(key)) return 'session still present'
            if (previous && JSON.stringify(wx.getStorageSync(label) || null) !== previous)
              return 'label mismatch'
            return 'restored'
          } catch (e) {
            return 'cleanup: ' + e.message
          }
        },
        session,
        previous || '',
        label
      )
      if (restored !== 'restored') throw Error('Local session restoration: ' + restored)
      console.log('Verified WeChat session restoration')
    } finally {
      try { await cleanup(mp) } finally { mp.disconnect() }
    }
  }
  fs.writeFileSync(path.join(__dirname, '../target/wechat-live.json'), JSON.stringify(report, null, 2))
}
run()
  .then(() => {
    clearTimeout(end)
    process.exit(0)
  })
  .catch((e) => {
    console.error(String(e.message).slice(0, 700))
    process.exit(e.message.includes('did not start') ? 3 : 1)
  })
