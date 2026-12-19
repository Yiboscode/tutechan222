import assert from 'node:assert/strict'
import test from 'node:test'
import { createWorkspace } from '../src/liyun/workspace.ts'
import { commerce } from '../src/liyun/modules/commerce.ts'
import { fulfillment } from '../src/liyun/modules/fulfillment.ts'
import { partners } from '../src/liyun/modules/partners.ts'
import { office } from '../src/liyun/modules/office.ts'
import { system } from '../src/liyun/modules/system.ts'

const groups = [...commerce, ...fulfillment, ...partners, ...office, ...system]
const open = () => {
  let data: string | null = null
  return createWorkspace(groups, { read: () => data, write: (value) => { data = value } })
}

test('every registered business view has 100 distinct records and wired relationship targets', () => {
  const workspace = open()
  assert.equal(groups.length, 16)
  assert.equal(workspace.registry.size, 128)
  for (const resource of workspace.registry.values()) {
    const rows = workspace.rows(resource.slug)
    assert.equal(rows.length, 100, resource.slug)
    assert.equal(new Set(rows.map(row => row.id)).size, 100, resource.slug)
    assert.ok(rows.every(row => row.id && row.title && row.status), resource.slug)
    const fields = [...resource.fields, ...(resource.actions || []).flatMap(action => action.fields || [])]
    for (const field of fields) if (field.relation) assert.ok(workspace.registry.has(field.relation), field.relation)
  }
})

test('simulated payment deducts stock once and over-refund cannot mutate the account', () => {
  const workspace = open()
  const item = workspace.find('mall-products', 'mall-products-1')
  assert.ok(item)
  const order = workspace.add('mall-orders', {
    title:'端到端试单', product:item.id, quantity:2, city:item.city,
    customer:'模拟收货人', address:'城市模拟服务点 1 号', delivery:'快递'
  }, '运营管理员')
  workspace.run('mall-orders', order.id, '模拟收款', {channel:'支付宝支付'}, '收银复核')
  const result = workspace.find('mall-orders', order.id)!
  assert.equal(result.status, '待发货')
  assert.equal(result.channel, '支付宝支付')
  assert.equal(workspace.find('mall-products', item.id)?.available, Number(item.available) - 2)
  assert.equal(workspace.rows('mall-payments').filter(row => row.order === order.id).length, 1)
  assert.throws(() => workspace.run('mall-orders', order.id, '模拟收款', {channel:'支付宝支付'}, '收银复核'), /状态/)
  assert.throws(() => workspace.add('mall-refunds', {title:'越额退款', order:order.id, type:'仅退款',
    city:item.city, amount:Number(result.amount) + 1, quantity:1, reason:'退款金额大于付款金额'}, '客服'), /可退余额/)
  assert.equal(workspace.find('mall-orders', order.id)?.refunded, undefined)
})


function sale(delivery = '快递') {
  const workspace = open()
  const item = workspace.find('mall-products', 'mall-products-1')!
  const order = workspace.add('mall-orders', {
    title: '售后测试', product: item.id, quantity: 2, city: item.city,
    customer: '模拟收货人', address: '模拟地址', delivery
  }, '客服')
  workspace.run('mall-orders', order.id, '模拟收款', { channel: '微信支付' }, '收银')
  function approve(type: string, amount: number) {
    const { id } = workspace.add('mall-refunds', { title: '售后申请', order: order.id, type,
      city: item.city, amount, quantity: 1, reason: '包装破损' }, '客户')
    workspace.run('mall-refunds', id, '同意售后', { decision: '核对通过' }, '客服')
    return id
  }
  return { workspace, item, id: order.id, approve }
}

test('全额退款关闭两种发货路径，累计退款只回补一次库存', () => {
  for (const delivery of ['快递', '同城配送']) {
    const { workspace, id, item, approve } = sale(delivery)
    const first = approve('仅退款', 20)
    workspace.run('mall-refunds', first, '模拟退款', {}, '财务')
    assert.equal(workspace.find('mall-orders', id)?.status, '待发货')
    assert.equal(workspace.find('mall-products', item.id)?.available, Number(item.available) - 2)
    const last = approve('仅退款', 59.8)
    workspace.run('mall-refunds', last, '模拟退款', {}, '财务')
    assert.equal(workspace.find('mall-orders', id)?.status, '已退款')
    assert.equal(workspace.find('mall-orders', id)?.refunded, 79.8)
    assert.throws(() => workspace.run('mall-orders', id, '推送同城配送', { slot: '上午' }, '商家'), /状态/)
    assert.throws(() => workspace.run('mall-orders', id, '录入快递单', { carrier: '模拟', tracking: 'A' }, '商家'), /状态/)
    assert.throws(() => workspace.run('mall-refunds', last, '模拟退款', {}, '财务'), /状态/)
    assert.equal(workspace.find('mall-products', item.id)?.available, item.available)
  }
})

test('补发只创建履约记录并核减一次库存，不产生退款', () => {
  const { workspace, id, item, approve } = sale()
  const request = approve('补发', 39.9)
  assert.equal(workspace.find('mall-refunds', request)?.status, '待补发')
  assert.equal(workspace.find('mall-refunds', request)?.amount, 0)
  assert.throws(() => workspace.run('mall-refunds', request, '模拟退款', {}, '财务'), /状态/)
  const ship = () => workspace.run('mall-refunds', request, '登记补发', {
    replacementCarrier: '模拟快递', replacementTracking: 'MOCK-1'
  }, '客服')
  ship()
  assert.throws(ship, /状态/)
  workspace.run('mall-refunds', request, '确认补发签收', { replacementReceipt: '签收凭证' }, '客服')
  assert.equal(workspace.find('mall-products', item.id)?.available, Number(item.available) - 3)
  assert.equal(workspace.find('mall-orders', id)?.refunded, undefined)
  assert.equal(workspace.find('mall-refunds', request)?.status, '已补发')
  assert.equal(workspace.find('mall-refunds', request)?.refundNumber, undefined)
})

test('入驻材料按不同步骤保留，补件不覆盖原申请，重复主体不能新增', () => {
  const workspace = open()
  const slug = 'merchant-onboarding'
  const old = workspace.find(slug, slug + '-1')!
  const values = { ...old, id: undefined, title: '新申请', creditCode: 'sim-001', proof: '基础材料' }
  const { id } = workspace.add(slug, values, '申请人')
  assert.throws(() => workspace.add(slug, { ...values, creditCode: ' SIM-001 ' }, '申请人'), /信用代码/)
  workspace.run(slug, id, '提交入驻', { proof: '第一次提交' }, '申请人')
  workspace.run(slug, id, '确认资质初审', { proof: '第一次核对' }, '初审人')
  workspace.run(slug, id, '一次性通知补件', { correction: '补交附件' }, '品控员')
  workspace.edit(slug, id, { proof: '更新材料' }, '申请人')
  workspace.run(slug, id, '提交入驻', { proof: '第二次提交' }, '申请人')
  workspace.run(slug, id, '确认资质初审', { proof: '第二次核对' }, '初审人')
  const row = workspace.find(slug, id)!
  assert.equal(row.proof, '更新材料')
  assert.equal(row.submissionProof, '第二次提交')
  assert.equal(row.initialProof, '第二次核对')
  for (const item of ['基础材料','第一次提交','第一次核对','补交附件','更新材料','第二次提交','第二次核对']) {
    assert.ok(String(row.materialHistory).includes(item), item)
  }
})

test('已开通商户变更关键资料后重审，原合作价目停止上架', () => {
  const workspace = open()
  const slug = 'merchant-onboarding'
  const id = slug + '-1'
  workspace.edit(slug, id, { bank: '2099', creditCode: 'sim-002' }, '管理员')
  assert.equal(workspace.find(slug, id)?.status, '待补件')
  assert.equal(workspace.find('merchant-skus', 'merchant-skus-1')?.status, '待书面确认')
  assert.throws(() => workspace.run('merchant-skus', 'merchant-skus-1', '按书面确认启用', {}, '采购'), /复核开通/)
  assert.throws(() => workspace.run(slug, id, '签约并开通', {}, '财务'), /状态/)
  workspace.run(slug, id, '提交入驻', { proof: '新主体材料' }, '管理员')
  assert.equal(workspace.find(slug, id)?.status, '待初审')
})
