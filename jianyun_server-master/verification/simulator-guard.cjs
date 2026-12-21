/** Validate the actual CLI working directory. Never attach a runner to the release folder. */
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const read = file => JSON.parse(fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, ''))
const dir = fs.realpathSync(process.cwd())
const name = path.basename(path.dirname(dir))
assert.match(name, /^(?:liyun-wx|walk)-[a-z0-9_]{8}$/)
assert.equal(dir, path.resolve(__dirname, '../target', name, 'mp-weixin'))
const { origin } = read('../mp-media.json')
assert.match(origin, /^https:\/\/127\.0\.0\.1:\d{4,5}$/)
if (process.env.LOCAL_MALL_URL) assert.equal(origin + '/mall-api', process.env.LOCAL_MALL_URL)
const config = read('project.config.json')
assert.equal(config.setting.urlCheck, false)
if (process.env.LY_WECHAT_USE_PROJECT_ID === '1') {
  const reference = process.env.LY_WECHAT_REFERENCE_PROJECT ||
    path.resolve(__dirname, '../../liyun-miniapp/dist/build/mp-weixin')
  const release = read(path.join(reference, 'project.config.json'))
  assert.ok(/^wx[0-9a-f]{16}$/.test(release.appid) && release.setting.urlCheck === true)
  assert.ok(config.appid === release.appid, 'Unexpected simulator ID')
} else {
  assert.ok(config.appid === 'touristappid')
}
const prefix = 'qa:' + name + ':'
for (const file of ['pages/mall-client.js', 'pages/liyun-work/work.js']) {
  assert.ok(fs.readFileSync(file, 'utf8').includes(prefix), file)
}
const key = name => prefix + name
async function cleanup(mp) {
  const removed = await mp.evaluate(function (prefix) {
    const keys = wx.getStorageInfoSync().keys.filter(k => k.startsWith(prefix))
    for (const name of keys) wx.removeStorageSync(name)
    return !wx.getStorageInfoSync().keys.some(k => k.startsWith(prefix))
  }, prefix)
  assert.equal(removed, true, 'Simulator could not clear the scoped test entries')
  console.log('Verified removal of isolated simulator entries')
}
module.exports = { key, cleanup }
