// Shared by the native tab pages and the work subpackage. Keep demo data out of this module.
import { sessionLabelKey } from './mall-mode.js';

const fixedApi = String(import.meta.env.SHOPRO_WORK_API || '')
  .trim()
  .replace(/\/$/, '');
let wxApi = '';
// #ifdef MP-WEIXIN
wxApi = 'https://liyunzp.ltd/mall-api';
// #endif
export const configured = fixedApi || wxApi;
export const modeKey = 'liyun.work.endpoint.v1';
export const tokenKey = 'liyun.work.session.v1:' + (configured || 'same-origin');
let web = false;
// #ifdef H5
web = typeof window === 'undefined' || !window.__LIYUN_OFFLINE_PREVIEW__;
// #endif
export const canConnect = (web || !!wxApi) && !fixedApi;
export const preview = () => !fixedApi && (!canConnect || uni.getStorageSync(modeKey) !== 'server');
export const canChoose = () => !fixedApi;
export const hasSession = () => !!uni.getStorageSync(tokenKey);

export function forgetSession() {
  uni.removeStorageSync(tokenKey);
  uni.removeStorageSync(sessionLabelKey);
}
export function connection(anonymous = false) {
  // #ifdef H5
  if ((!configured || configured === '/mall-api') && !window.isSecureContext)
    throw new Error('请使用 HTTPS 或本机地址登录');
  // #endif
  if (!configured && !web) throw new Error('尚未配置业务服务地址');
  if (
    configured &&
    !/^https:\/\/[^/?#@]+\/mall-api$/.test(configured) &&
    !(web && configured === '/mall-api')
  ) {
    throw new Error('业务接口地址配置无效');
  }
  const token = !anonymous && uni.getStorageSync(tokenKey);
  if (!anonymous && !token) throw new Error('请先登录岗位账号');
  return { base: configured || '/mall-api', token };
}
export async function serverRequest(
  url,
  body,
  method = body === undefined ? 'GET' : 'POST',
  anonymous = false,
) {
  const { base, token } = connection(anonymous);
  return new Promise((resolve, reject) =>
    uni.request({
      url: base + url,
      timeout: 12000,
      method,
      data: body,
      header: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: 'Bearer ' + token } : {}),
      },
      success: (res) => {
        if (
          res.statusCode >= 200 &&
          res.statusCode < 300 &&
          res.data &&
          typeof res.data === 'object' &&
          'data' in res.data
        ) {
          resolve(res.data.data);
          return;
        }
        if (res.statusCode === 401 && uni.getStorageSync(tokenKey) === token) forgetSession();
        const err = new Error(res.data?.error?.message || '业务后台未连接，请确认服务已启动');
        err.code = res.data?.error?.code;
        err.status = res.statusCode;
        reject(err);
      },
      fail: () => reject(new Error('网络异常，请检查连接后重试')),
    }),
  );
}
