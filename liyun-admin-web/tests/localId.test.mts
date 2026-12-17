import test from 'node:test'
import assert from 'node:assert/strict'
import { localId } from '../src/liyun/localId.ts'

test('HTTP 预览环境中模拟记录和附件无需 randomUUID 也能生成独立编号', () => {
  const available = { getRandomValues: globalThis.crypto.getRandomValues.bind(globalThis.crypto) }
  const ids = new Set(Array.from({ length: 3000 }, () => localId(available)))
  assert.equal(ids.size, 3000)
  for (const id of ids) assert.match(id, /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/)
  assert.equal(new Set(Array.from(ids, id => id.slice(0, 18))).size, ids.size)
})
