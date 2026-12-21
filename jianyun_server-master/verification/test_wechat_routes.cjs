const test = require('node:test')
const assert = require('node:assert/strict')
const { merchantStateSelector, merchantLoginRequired } = require('./wechat.cjs')

test('select the login state inside the work page, not the outer layout with the same scope', () => {
  const wxml = '<s-layout class="data-v-a3"><view class="work data-v-a3">' +
    '<work-state wx:if="{{a}}" class="qa-member-state data-v-a3" u-p="{{c}}"/></view></s-layout>'
  assert.equal(merchantStateSelector(wxml), '.qa-member-state')
  assert.throws(() => merchantStateSelector('<view class="work"/>'), /Missing merchant login state/)
})

test('offline merchant application requires the rendered member login message on the current page', () => {
  const label = {
    route: 'pages/liyun-work/merchant-apply', width: 300, height: 24,
    message: '请先连接业务后台并登录会员账号',
  }
  assert.equal(merchantLoginRequired(label), true)
  assert.equal(merchantLoginRequired(null), false)
  for (const override of [{ route: 'pages/liyun-work/customer' }, { width: 0 }, { height: 0 }])
    assert.equal(merchantLoginRequired({ ...label, ...override }), false)
  for (const message of ['正在读取岗位信息', '当前账号未开通此岗位', '加载失败', '我的入驻申请'])
    assert.equal(merchantLoginRequired({ ...label, message }), false)
})
