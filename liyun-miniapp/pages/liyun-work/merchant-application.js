export const applicationStates = {
  pending: '待审核', revision: '待补件', approved: '已通过', rejected: '已驳回',
};
export const applicationActions = {
  submit: '提交申请', resubmit: '补件重提', approve: '审核通过', reject: '审核驳回', return: '退回补件',
};

export function merchantFields(input) {
  const text = (key) => String(input[key] ?? '').trim();
  const details = {
    name: text('name'), registration_no: text('registration_no').toUpperCase(),
    legal_name: text('legal_name'), phone: text('phone'), city_id: text('city_id'), address: text('address'),
  };
  if (!details.name || details.name.length > 200) throw new Error('请核对商家全称');
  if (!/^[A-Z0-9]{18}$/.test(details.registration_no)) throw new Error('登记号须为 18 位英文字母或数字');
  if (!details.legal_name || details.legal_name.length > 100) throw new Error('请核对法定代表人姓名');
  if (!/^1\d{10}$/.test(details.phone)) throw new Error('请填写 11 位手机号');
  if (!details.city_id) throw new Error('请选择经营城市');
  if (!details.address || details.address.length > 500) throw new Error('请填写经营地址');
  return details;
}

export function merchantSubmission(details, license, key, previous) {
  if (!license) throw new Error('请上传营业执照');
  const payload = { ...merchantFields(details), license_id: license };
  if (!previous) {
    if (!key) throw new Error('申请编号无效，请重新填写');
    return { url: '/merchant-applications', body: { ...payload, idempotency_key: key } };
  }
  if (!previous.id || previous.status !== 'revision' || !Number.isInteger(previous.version))
    throw new Error('当前申请不能补件，请刷新核对');
  return {
    url: '/merchant-applications/' + encodeURIComponent(previous.id) + '/resubmit',
    body: { ...payload, version: previous.version },
  };
}
