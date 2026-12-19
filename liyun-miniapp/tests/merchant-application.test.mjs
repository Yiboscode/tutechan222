import test from 'node:test';
import assert from 'node:assert/strict';
import { merchantFields, merchantSubmission } from '../pages/liyun-work/merchant-application.js';

const form = {
  name:' 测试商户 ', registration_no:'abcd12345678901234', legal_name:'测试', phone:'13800000000',
  city_id:'test', address:'模拟经营地址', applicant_id:'ignored', status:'ignored',
};
test('新提交只携带表单字段、本人执照编号和提交键，保留完整登记号', () => {
  const first = merchantSubmission(form,'m_test','apply-once');
  assert.equal(first.url, '/merchant-applications');
  assert.equal(first.body.name,'测试商户');
  assert.equal(first.body.registration_no, 'ABCD12345678901234');
  assert.equal(first.body.idempotency_key,'apply-once');
  assert.equal(first.body.license_id, 'm_test');
  assert.equal(first.body.applicant_id, undefined);
  assert.equal(first.body.status, undefined);
  assert.deepEqual(merchantSubmission(form,'m_test','apply-once'),first);
});
test('入驻补件针对原申请版本，可更新执照，不回传申请人、历史或旧提交键', () => {
  const row = { id:'ma_1', status:'revision', version:2 };
  const next = merchantSubmission(form, 'm_new', 'ignored', row);
  assert.equal(next.url, '/merchant-applications/ma_1/resubmit');
  assert.equal(next.body.version, 2);
  assert.equal(next.body.license_id,'m_new');
  assert.equal(next.body.idempotency_key,undefined);
  for (const status of ['pending','approved','rejected'])
    assert.throws(() => merchantSubmission(form,'m_new','ignored',{ ...row, status }));
});
test('缺少执照或城市、手机号和登记号格式不符时中止提交', () => {
  assert.throws(() => merchantSubmission(form,'','apply-once'));
  for (const invalid of [{phone:'130'},{city_id:''},{registration_no:'abcd'},{name:' '}])
    assert.throws(() => merchantFields({...form,...invalid}));
});
