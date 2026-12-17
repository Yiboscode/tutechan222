import assert from 'node:assert/strict'
import test from 'node:test'
import { createWorkspace } from '../src/liyun/workspace.ts'
import { commerce } from '../src/liyun/modules/commerce.ts'
import { fulfillment } from '../src/liyun/modules/fulfillment.ts'
import { partners } from '../src/liyun/modules/partners.ts'
import { office } from '../src/liyun/modules/office.ts'
import { system } from '../src/liyun/modules/system.ts'

const groups = [...commerce, ...fulfillment, ...partners, ...office, ...system]
const open = () => createWorkspace(groups, { read: () => null, write: () => {} })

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

