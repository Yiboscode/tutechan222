// Shared by the main tab pages. Authorization is checked again by the server on every operation.
export const sessionLabelKey = 'liyun.work.label.v1';
export const liveMall = () =>
  !(typeof window !== 'undefined' && window.__LIYUN_OFFLINE_PREVIEW__) &&
  (!!import.meta.env.SHOPRO_WORK_API || uni.getStorageSync('liyun.work.endpoint.v1') === 'server');
export const onlinePage = (tab) =>
  '/pages/liyun-work/index?go=customer&tab=' + encodeURIComponent(tab);
