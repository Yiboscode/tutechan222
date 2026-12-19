import { ref } from 'vue';
import { sampleRequest } from './sample-store.js';
import { onShow } from '@dcloudio/uni-app';
import { access, pages, reviewer } from './model.js';
import {
  actors,
  actorById,
  defaults,
  createOffice,
  deliveryOverview,
  prepareDelivery,
  previewStep,
  previewTasks,
} from './preview.js';
import { water } from '../../mock/water.js';
import { sessionLabelKey } from '../mall-mode.js';
import { quickActions } from './navigation.js';

export const root = '/pages/liyun-work/';
const fixedApi = String(import.meta.env.SHOPRO_WORK_API || '')
  .trim()
  .replace(/\/$/, '');
let wxApi = '';
// #ifdef MP-WEIXIN
wxApi = 'https://liyunzp.ltd/mall-api';
// #endif
export const configured = fixedApi || wxApi;
const modeKey = 'liyun.work.endpoint.v1';
const roleKey = 'liyun.work.actor.v1';
const tokenKey = 'liyun.work.session.v1:' + (configured || 'same-origin');
let web = false;
// #ifdef H5
web = typeof window === 'undefined' || !window.__LIYUN_OFFLINE_PREVIEW__;
// #endif
export const canConnect = (web || !!wxApi) && !fixedApi;
export const preview = () => !fixedApi && (!canConnect || uni.getStorageSync(modeKey) !== 'server');
export const canChoose = () => !fixedApi;
export const path = (id) => encodeURIComponent(id);
export const toast = (title) => uni.showToast({ title, icon: 'none', duration: 2100 });
export const confirm = (title, content, button = '确认') =>
  new Promise((resolve) =>
    uni.showModal({
      title,
      content,
      confirmText: button,
      confirmColor: '#08786d',
      success: (result) => resolve(result.confirm),
      fail: () => resolve(false),
    }),
  );
export function openPage(url, replace = false) {
  const options = { url, fail: () => toast('页面打开失败，请返回重试') };
  return replace ? uni.redirectTo(options) : uni.navigateTo(options);
}
export const chooseActor = (id) => {
  if (preview() && actorById(id)) uni.setStorageSync(roleKey, id);
};
export const localActor = () => actorById(uni.getStorageSync(roleKey)) || actorById('manager');
export function forgetSession() {
  uni.removeStorageSync(tokenKey);
  uni.removeStorageSync(sessionLabelKey);
}
export const signOut = async () => {
  try {
    if (!preview() && uni.getStorageSync(tokenKey)) await request('/auth/logout', {});
  } finally {
    forgetSession();
  }
};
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
export async function request(
  url,
  body,
  method = body === undefined ? 'GET' : 'POST',
  anonymous = false,
) {
  if (preview() && !anonymous) return sampleRequest(localActor(), url, body, method);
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
export async function connect(enabled) {
  if (!canConnect) throw new Error('此版本的服务地址已固定');
  if (enabled) {
    const health = await request('/health', undefined, 'GET', true);
    if (health?.status !== 'ok') throw new Error('当前地址没有可用的业务后台');
    // The public review gateway deliberately only serves catalog and media. Do not send credentials there.
    try {
      const boot = await request('/bootstrap', undefined, 'GET', true);
      if (!boot || !boot.capabilities) throw new Error('服务未就绪');
    } catch (error) {
      if (error.status === 403 || error.status === 404) throw new Error('当前站点仅开放模拟操作');
      throw error;
    }
    uni.setStorageSync(modeKey, 'server');
  } else {
    await signOut();
    uni.removeStorageSync(modeKey);
  }
}
export async function login(username, password) {
  if (preview()) throw new Error('请先连接业务服务');
  const data = await request(
    '/auth/login',
    { username: username.trim(), password, client: 'bearer' },
    'POST',
    true,
  );
  if (!data?.token) throw new Error('登录会话无效');
  uni.setStorageSync(tokenKey, data.token);
  return data.user;
}
export async function identity() {
  if (preview()) return localActor();
  const session = uni.getStorageSync(tokenKey);
  if (!session) {
    forgetSession();
    return null;
  }
  const account = await request('/work/me');
  if (uni.getStorageSync(tokenKey) !== session) throw new Error('登录身份已改变，请刷新');
  uni.setStorageSync(sessionLabelKey, {
    name: account.name,
    role: account.role,
    department: account.department,
    jobs: quickActions({ ...account, online: true }).filter((job) => job.key !== 'customer'),
  });
  return { ...account, online: true };
}
export function enter(key, me, replace = false, shortcut = false) {
  if (!pages[key]) return;
  if (preview() && shortcut) {
    if (
      !access(me, key) ||
      (key === 'approval' && !reviewer(me)) ||
      (key === 'apply' && !me.duties.includes('employee'))
    ) {
      chooseActor(defaults[key]);
      me = localActor();
    }
  }
  if (!access(me, key)) {
    toast('当前账号未开通该岗位');
    return;
  }
  if (preview()) {
    if (key === 'merchant') return openPage('/pages/liyun-water/business', replace);
    if (key === 'channel') return openPage('/pages/liyun-account/extra/channel', replace);
    if (key === 'store' || key === 'manage')
      return openPage(
        '/pages/liyun-water/workbench?tab=' +
          (key === 'manage' ? 'issue' : 'delivery') +
          '&actor=' +
          me.id,
        replace,
      );
  }
  openPage(root + pages[key][1], replace);
}
export function useWork(job, load, preserveDraft) {
  const me = ref(null),
    busy = ref(false),
    error = ref(''),
    local = ref(preview());
  let serial = 0,
    session = '';
  async function refresh() {
    const generation = ++serial;
    local.value = preview();
    const active = local.value ? '' : uni.getStorageSync(tokenKey);
    error.value = '';
    me.value = null;
    try {
      const activeJob = typeof job === 'function' ? job() : job;
      if (local.value && ['customer','manage','store','merchant','channel'].includes(activeJob)) {
        const current = localActor();
        if (activeJob === 'customer') chooseActor('employee');
        else if (!access(current, activeJob)) chooseActor(defaults[activeJob]);
      }
      const person = await identity();
      if (generation !== serial) return;
      if (!(local.value && activeJob === 'customer') && !access(person, activeJob))
        throw new Error(person ? '当前账号未开通此岗位' : '请先登录岗位账号');
      await load(person);
      if (generation === serial) {
        session = active;
        me.value = person;
      }
    } catch (e) {
      if (generation === serial) error.value = e.message || '加载失败';
    }
  }
  async function run(fn) {
    if (busy.value || !me.value) return;
    busy.value = true;
    try {
      if (
        local.value !== preview() ||
        (preview() ? me.value.id !== localActor().id : session !== uni.getStorageSync(tokenKey))
      ) {
        await refresh();
        throw new Error('登录身份已改变，请重新核对');
      }
      return await fn(me.value);
    } catch (e) {
      toast(e.message || '操作失败');
      if (e.status === 401 || e.code === 'STALE' || e.code === 'TASK_TAKEN') await refresh();
    } finally {
      busy.value = false;
    }
  }
  onShow(() => {
    // Native photo pickers hide and show the page. Never discard the pending receipt on return.
    if (
      me.value &&
      preserveDraft?.() &&
      local.value === preview() &&
      (local.value ? me.value.id === localActor().id : session === uni.getStorageSync(tokenKey))
    )
      return;
    refresh();
  });
  return { me, busy, error, local, run, refresh };
}
// UniApp rewrites direct API calls at compile time. Avoid passing its global object as a store.
const cache = {
  getStorageSync: (key) => uni.getStorageSync(key),
  setStorageSync: (key, value) => uni.setStorageSync(key, value),
};
const localOffice = createOffice(cache);
export async function queueCounts(me) {
  if (!access(me, 'approval') && !access(me, 'rider') && !access(me, 'board')) return {};
  if (!preview()) return request('/work/summary?dashboard=true');
  if (access(me, 'station') || access(me, 'rider')) prepareDelivery(cache);
  return {
    ...(access(me, 'approval') ? localOffice.overview(me) : {}),
    ...(access(me, 'board') ? { department_report: localOffice.departmentReport(me) } : {}),
    ...deliveryOverview(me),
  };
}
export const fulfillmentPage = (kind, tab, page = 1, size = 30) => {
  if (
    !['store', 'merchant'].includes(kind) ||
    !['paid', 'shipped'].includes(tab) ||
    !Number.isInteger(page) ||
    page < 1 ||
    ![1, 30].includes(size)
  )
    throw new Error('订单查询参数无效');
  return request(
    '/' +
      kind +
      '/orders?status=' +
      tab +
      '&fulfillment_only=true&page_size=' +
      size +
      '&page=' +
      page,
  );
};
export const listApplications = (me, tab, page = 1, query = '', kind = '') =>
  preview()
    ? localOffice.list(me, tab, page, query, kind)
    : request(
        '/work/applications?tab=' +
          tab +
          '&page=' +
          page +
          (query ? '&q=' + path(query) : '') +
          (kind ? '&kind=' + path(kind) : ''),
      );
export const application = (me, id) =>
  preview() ? localOffice.detail(me, id) : request('/work/applications/' + path(id));
export const sendForm = (me, form, key, revision) =>
  preview()
    ? localOffice.submit(me, form, key)
    : request('/work/applications', { form, idempotency_key: key, rule_revision: revision });
export const decide = (me, id, input) =>
  preview()
    ? localOffice.decide(me, id, input)
    : request('/work/applications/' + path(id) + '/decision', input);
export const listTasks = (me, tab, page = 1, filter = 'all', focus = '') => {
  if (!preview())
    return request(
      '/work/deliveries?tab=' +
        tab +
        '&page=' +
        page +
        '&filter=' +
        path(filter) +
        (focus ? '&order_id=' + path(focus) : ''),
    );
  prepareDelivery(cache);
  return previewTasks(me, tab, page, filter, focus);
};
export const listRiders = (me) =>
  preview()
    ? actors
        .filter((a) => a.role === 'rider' && a.city_id === me.city_id)
        .map((a) => ({
          id: a.id,
          name: a.name,
          active_count: water.deliveryOrders(a).filter((t) => t.status === 'delivering').length,
        }))
    : request('/work/riders');
export const deliver = (me, row, input, station) =>
  preview()
    ? previewStep(me, row, input, station)
    : request('/work/deliveries/' + path(row.id), input);
