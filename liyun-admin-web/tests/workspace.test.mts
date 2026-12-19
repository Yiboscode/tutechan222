import assert from 'node:assert/strict'
import test from 'node:test'
import { createWorkspace, csvFor } from '../src/liyun/workspace.ts'
import type { ModuleGroup, Values } from '../src/liyun/model.ts'

const groups: ModuleGroup[] = [
  {
    key: 'sample',
    title: '采购',
    resources: [
      {
        slug: 'requests',
        title: '采购申请',
        statuses: ['待审核', '已通过'],
        fields: [{ key: 'amount', label: '金额', type: 'currency', required: true, min: 1 }],
        seed: (i) => ({ title: '采购单 ' + i, amount: 2000 + i }),
        actions: [
          {
            label: '通过',
            from: ['待审核'],
            run(row, _, ctx) {
              ctx.update('requests', row.id, { status: '已通过' })
              ctx.create('bills', { title: row.title, amount: row.amount })
            }
          },
          {
            label: '失败路径',
            run(row, _, ctx) {
              ctx.update('requests', row.id, { amount: 600 })
              throw new Error('复核失败')
            }
          }
        ]
      },
      {
        slug: 'bills',
        title: '付款单',
        fields: [{ key: 'amount', label: '金额', type: 'currency' }],
        seed: (i) => ({ title: '付款 ' + i, amount: i })
      }
    ]
  }
]

function fixture() {
  let persisted: string | undefined
  const storage = { read: () => persisted, write: (value: string) => { persisted = value } }
  return { storage, store: createWorkspace(groups, storage) }
}

test('each page seeds 100 stable unique records and saves only changes', () => {
  const { storage, store } = fixture()
  const requests = store.rows('requests')
  assert.equal(requests.length, 100)
  assert.equal(new Set(requests.map(r => r.id)).size, 100)
  assert.equal(requests[0].id, 'requests-1')
  store.edit('requests', requests[0].id, { amount: 35 }, '复核人')
  const restored = createWorkspace(groups, storage)
  assert.equal(restored.rows('requests')[0].amount, 35)
  assert.equal(restored.rows('requests').length, 100)
  assert.ok((storage.read()?.length ?? 0) < 2000)
})

test('actions commit two records atomically and stale repeat cannot create a duplicate', () => {
  const { store } = fixture()
  store.run('requests', 'requests-1', '通过', {}, '复核人')
  assert.equal(store.find('requests', 'requests-1')?.status, '已通过')
  assert.equal(store.rows('bills').length, 101)
  assert.throws(() => store.run('requests', 'requests-1', '通过', {}, '复核人'), /状态/)
  assert.equal(store.rows('bills').length, 101)
  assert.equal(store.audit('requests', 'requests-1').length, 1)
})

test('action and form failures preserve state and exported values are escaped', () => {
  const { store } = fixture()
  assert.throws(() => store.run('requests', 'requests-1', '失败路径', {}, '复核人'), /复核失败/)
  assert.equal(store.find('requests', 'requests-1')?.amount, 2001)
  assert.throws(() => store.edit('requests', 'requests-1', { amount: -1 }, '复核人'), /金额/)
  const created = store.add('requests', { title: '=2+3', amount: 5 }, '录入人')
  const result = csvFor(groups[0].resources[0], [created])
  assert.ok(result.includes("'=2+3"))
  store.remove('requests', [created.id, 'requests-1'], '复核人')
  assert.equal(store.rows('requests').length, 99)
})


test('另一个窗口有更新时，陈旧快照不能覆盖数据与日志', () => {
  const { storage, store } = fixture()
  const second = createWorkspace(groups, storage)
  store.edit('requests', 'requests-1', { amount: 35 }, '甲')
  assert.throws(() => second.edit('requests', 'requests-2', { amount: 50 }, '乙'), /刷新/)
  const restored = createWorkspace(groups, storage)
  assert.equal(restored.find('requests', 'requests-1')?.amount, 35)
  assert.equal(restored.audit().length, 1)
  restored.edit('requests', 'requests-2', { amount: 50 }, '乙')
  const final = createWorkspace(groups, storage)
  assert.equal(final.find('requests', 'requests-1')?.amount, 35)
  assert.equal(final.find('requests', 'requests-2')?.amount, 50)
  assert.equal(final.audit().length, 2)
})
