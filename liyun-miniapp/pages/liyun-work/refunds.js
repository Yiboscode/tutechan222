export const refundState = {
  requested: '待审核',
  rejected: '已驳回',
  approved: '审核通过，等待退款',
  processing: '渠道处理中',
  refunded: '退款已完成',
};

export function canRefund(order) {
  if (!order || (order.refund && order.refund.status !== 'rejected')) return false;
  if (order.kind === 'ticket')
    return order.status === 'paid' && (order.ticket?.remaining > 0 || order.ticket?.frozen > 0);
  return ['goods', 'water'].includes(order.kind) &&
    ['paid', 'shipped', 'delivering', 'delivered', 'completed'].includes(order.status);
}

export function refundRequest(order, type, reason) {
  if (!canRefund(order)) throw new Error('订单暂不支持退款，请刷新核对');
  if (!['refund', 'counterfeit'].includes(type) || (order.kind === 'ticket' && type !== 'refund'))
    throw new Error('请核对售后类型');
  const text = reason.trim();
  if (!text || text.length > 2000) throw new Error('请填写 1 至 2000 字退款原因');
  return { type, reason: text };
}
