// Keep customer data out of saved preferences and other riders' lists.
export function stopOrder(rows, orderedIds = []) {
  const candidates = new Map(
    rows
      .filter(
        (row) => row && row.id && row.address && row.phase !== 'signed' && row.phase !== 'pool',
      )
      .map((row) => [row.id, row]),
  );
  const sorted = [];
  for (const id of orderedIds) {
    const row = candidates.get(id);
    if (row) {
      sorted.push(row);
      candidates.delete(id);
    }
  }
  return [...sorted, ...candidates.values()];
}
export function moveStop(stops, index, target) {
  const ids = stops.map((row) => row.id);
  if (![index, target].every((n) => Number.isInteger(n) && n >= 0 && n < ids.length)) return ids;
  ids.splice(target, 0, ...ids.splice(index, 1));
  return ids;
}
export const dragLabels = {
  accepted: '清点装车',
  loaded: '出发配送',
  departed: '到户签到',
  checked: '签收回单',
};
export const currentStep = (row) =>
  row.exception_note ? '处理异常' : dragLabels[row.phase] || '查看任务';
