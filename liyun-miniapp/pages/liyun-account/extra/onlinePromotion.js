// No QR payload is generated or persisted by the client. The two personal
// codes require both a marketing tier and the server's marketing.self right.
export const codeKinds = [
  { id: 'customer', label: '客户码' },
  { id: 'referral', label: '推荐码' },
  { id: 'company', label: '公司码' },
];
const isKind = (type) => codeKinds.some((kind) => kind.id === type);

function readCode(value, type, referral) {
  if (
    value?.type !== type ||
    !value.title ||
    !value.note ||
    !/^data:image\/(?:png|jpeg);base64,[A-Za-z0-9+/]+={0,2}$/.test(value.image)
  ) {
    throw new Error('推广码图片或说明无效，请刷新后重试');
  }
  if (type !== 'company' && referral && value.scene !== (type === 'customer' ? 's=' : 'r=') + referral) {
    throw new Error('推广编号已变更，请刷新后重试');
  }
  return { title: value.title, note: value.note, image: value.image, owner: value.owner_name };
}

// The view owns this instance. A tab change or leaving the page invalidates
// outstanding responses, so one code never appears under another code's title.
export function createOnlineDesk(state, request, hasSession) {
  let generation = 0;
  let profile = null;

  function clear(status, message = '') {
    profile = null;
    Object.assign(state, {
      status, message, type: '', code: null, personal: false, channel: false, tier: '', referral: '', channelError: '',
    });
  }

  function failed(error) {
    if (error.status === 401 || !hasSession()) {
      clear('login', error.message || '请重新登录后查看推广码');
    } else {
      state.status = 'error';
      state.message = error.message || '暂时无法获取推广码，请重试';
      state.code = null;
    }
  }

  async function select(type) {
    if (!profile || !isKind(type)) return;
    const current = ++generation;
    state.type = type;
    state.code = null;
    state.message = '';
    if (!hasSession()) return clear('login');
    if (type !== 'company' && !state.personal) {
      state.status = 'restricted';
      state.message = profile.tier == null
        ? '当前账号尚未加入营销体系，可使用公司码。'
        : '当前账号暂无个人推广权限，可使用公司码。';
      return;
    }
    state.status = 'loading';
    try {
      const result = await request('/marketing/qrcode?type=' + type);
      if (current !== generation) return;
      if (!hasSession()) return clear('login');
      state.code = readCode(result, type, state.referral);
      state.status = 'ready';
    } catch (error) {
      if (current === generation) failed(error);
    }
  }

  async function refresh(initial) {
    const current = ++generation;
    clear('loading');
    if (!hasSession()) return clear('login');
    try {
      // WorkDirectory also grants channel access to staff without a marketing tier.
      const [me, work] = await Promise.all([
        request('/marketing/me'),
        request('/work/me').then((value) => ({ value }), (error) => ({ error })),
      ]);
      if (current !== generation) return;
      if (work.error?.status === 401) throw work.error;
      if (!hasSession()) return clear('login');
      if (!me?.user?.id || (work.value && work.value.id !== me.user.id)) {
        throw new Error('账号信息有变，请刷新后重试');
      }
      profile = me;
      state.channel = work.value?.channel === true;
      if (work.error) state.channelError = work.error.message || '请重试';
      state.tier = me.tier_name || '';
      state.personal = me.tier != null &&
        (me.user.role === 'admin' ||
          (Array.isArray(me.permissions) && me.permissions.includes('marketing.self')));
      state.referral = state.personal ? me.referral_code : '';
      await select(isKind(initial) ? initial : state.personal ? 'customer' : 'company');
    } catch (error) {
      if (current === generation) failed(error);
    }
  }

  function dispose() {
    ++generation;
    clear('hidden');
  }
  return { refresh, select, dispose };
}
