const STORAGE_KEY = 'liyun:support';
const greeting = {
  id: 'welcome',
  sender: 'service',
  text: '你好，可以在这里咨询配送、水票和商品售后。请选择下方常见问题，或输入你的问题。',
};
export const supportTopics = ['配送范围', '水票核销', '申请售后', '优惠券使用'];

function replyTo(text) {
  if (/水票|核销/.test(text)) {
    return '在「水票水卡」的「我的水票」打开核销码，交给对应门店或配送员核验。下次使用时可以重新出码。';
  }
  if (/退|售后|坏|漏发/.test(text)) {
    return '请进入对应订单详情发起售后。已付款商品可查询退款进度，水卡按钱包中的剩余可退数量办理。';
  }
  if (/配|发货|范围/.test(text)) {
    return '社区订水按小区匹配服务门店。商品可配送范围和预约时段请在确认订单页查看。';
  }
  if (/券|优惠/.test(text)) {
    return '请在「我的优惠券」查看适用商品、有效期和使用规则。结算时可核对当前订单的优惠明细。';
  }
  return '已保存本机客服记录。你可以补充订单号，或者选择配送、水票、售后等常见问题查看办理入口。';
}

export function createSupportChat(storage, now = Date.now) {
  const messages = () => {
    const saved = storage.getStorageSync(STORAGE_KEY);
    return Array.isArray(saved) && saved.length ? saved : [greeting];
  };

  function send(value, relatedOrder = '') {
    const text = String(value ?? '').trim();
    if (!text.length || text.length > 300) throw new Error('请填写 1–300 个字');
    const orderNumber = String(relatedOrder ?? '').trim().slice(0, 40);
    const time = now();
    const current = messages();
    const sequence = (current[current.length - 1]?.sequence || 0) + 1;
    const next = [
      ...current,
      { id: 'customer-' + sequence, sequence, sender: 'customer', text, orderNumber, time },
      { id: 'reply-' + sequence, sequence, sender: 'service', text: replyTo(text), time },
    ].slice(-81);
    storage.setStorageSync(STORAGE_KEY, next);
    return next;
  }

  return { messages, send };
}
