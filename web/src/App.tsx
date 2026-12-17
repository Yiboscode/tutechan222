import { useCallback, useEffect, useState, type FormEvent } from 'react';
import Admin from './Admin';
import Merchant from './Merchant';
import Mobile from './Mobile';
import Service from './Service';
import { api, setCsrf } from './api';
import { AppContext, Toasts, toast, type User } from './shared';

const h5Enabled = import.meta.env.VITE_ENABLE_H5 === 'true' ||
  (import.meta.env.DEV && import.meta.env.VITE_ENABLE_H5 !== 'false');
const home = h5Enabled ? '#/mobile/home' : '#/login';

function destination(user: User) {
  if (user.role === 'admin') return '#/admin/dashboard';
  if (user.role === 'merchant') return '#/merchant/dashboard';
  if (!h5Enabled) return '#/mobile';
  if (user.role === 'store') return '#/mobile/store-home';
  if (user.role === 'rider') return '#/mobile/delivery';
  return home;
}

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [bootstrap, setBootstrap] = useState<any>({ config: {}, capabilities: {}, cities: [], communities: [] });
  const [loading, setLoading] = useState(true);
  const [failure, setFailure] = useState('');
  const [hash, setHash] = useState(location.hash || home);
  const refreshSession = useCallback(async () => {
    try { const info = await api.get('/bootstrap'); setBootstrap(info); setFailure(''); } catch (e) { setFailure(e instanceof Error ? e.message : '服务连接失败'); }
    try { const me = await api.get('/auth/me'); setUser(me.user); setCsrf(me.csrf_token); } catch { setUser(null); setCsrf(''); }
    setLoading(false);
  }, []);
  const logout = async () => { try { await api.post('/auth/logout'); } finally { setUser(null); setCsrf(''); location.hash = '#/login'; } };
  useEffect(() => { void refreshSession(); const listener = () => setHash(location.hash || home); const expired = () => { setUser(null); setCsrf(''); location.hash = '#/login'; }; window.addEventListener('hashchange', listener); window.addEventListener('mall-auth-expired', expired); return () => { window.removeEventListener('hashchange', listener); window.removeEventListener('mall-auth-expired', expired); }; }, [refreshSession]);
  const context = { user, config: bootstrap.config || {}, capabilities: bootstrap.capabilities || {}, cities: bootstrap.cities || [], communities: bootstrap.communities || [], refreshSession, logout };
  if (loading) return <main className="connection-state"><img src="/mall/brand.svg" width="56" height="56" alt="" /><p>正在连接澧沄臻品商城…</p></main>;
  if (failure) return <main className="connection-state"><h1>暂时无法连接商城</h1><p>{failure}</p><button className="button" onClick={() => void refreshSession()}>重新连接</button></main>;
  const register = h5Enabled && hash.startsWith('#/register');
  const mustChange = Boolean((user as any)?.must_change_password);
  let content;
  if (mustChange) content = <ForcePassword onDone={refreshSession} />;
  else if (hash.startsWith('#/service')) content = <Service />;
  else if (hash.startsWith('#/login') || hash.startsWith('#/register')) {
    content = <Login allowRegistration={h5Enabled} register={register} onSuccess={async () => {
      const me = await api.get('/auth/me');
      setUser(me.user);
      await refreshSession();
      location.hash = destination(me.user);
    }} />;
  } else if (hash === '#/account') {
    content = user ? <ForcePassword onDone={refreshSession} back={destination(user)} /> : <Access onLogin={() => location.hash = '#/login'} />;
  } else if (hash.startsWith('#/admin')) {
    content = user?.role === 'admin' ? <Admin /> : <Access onLogin={() => location.hash = '#/login'} />;
  } else if (hash.startsWith('#/merchant')) {
    content = user?.role === 'merchant' ? <Merchant /> : <Access onLogin={() => location.hash = '#/login'} />;
  } else if (h5Enabled) content = <Mobile />;
  else content = <main className="connection-state"><h1>请使用微信小程序</h1><p>在微信打开澧沄臻品商城，进入购物、门店或配送服务。</p>{user ? <button className="button" onClick={() => void logout()}>退出登录</button> : <a className="button" href="#/login">前往商家或平台登录</a>}</main>;
  return <AppContext.Provider value={context}>
    {bootstrap.capabilities?.sandbox && <div className="environment-notice">开发测试环境：使用独立服务端数据库，测试付款不会产生真实资金交易{bootstrap.capabilities?.logistics_mode === "mock" && "；物流为模拟数据"}</div>}
    {content}
    <Toasts />
  </AppContext.Provider>;
}

function ForcePassword({ onDone, back }: { onDone: () => Promise<void>; back?: string }) {
  const [busy, setBusy] = useState(false); const [error, setError] = useState(''); const [done, setDone] = useState('');
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const form = new FormData(event.currentTarget); setBusy(true); setError('');
    try {
      await api.post('/auth/password', { old_password: form.get('old_password'), new_password: form.get('new_password') });
      setDone('密码已修改，请使用新密码重新登录。');
      setTimeout(() => { location.hash = '#/login'; void onDone(); }, 1200);
    } catch (e) { setError(e instanceof Error ? e.message : '修改失败'); } finally { setBusy(false); }
  }
  return <main className="connection-state"><h1>{back ? '账户与安全' : '请先修改临时密码'}</h1>
    <p>{back ? '修改密码后，原有会话将全部失效。' : '管理员重置的临时密码仅用于登录，修改后原有会话将全部失效。'}</p>
    {done ? <p role="status">{done}</p> : <form onSubmit={submit} style={{ display: 'grid', gap: 10, minWidth: 300 }}>
      <label className="field"><span>当前密码</span><input name="old_password" type="password" required minLength={10} maxLength={128} autoComplete="current-password" /></label>
      <label className="field"><span>新密码（至少10位）</span><input name="new_password" type="password" required minLength={10} maxLength={128} autoComplete="new-password" /></label>
      {error && <p className="error-box" role="alert">{error}</p>}
      <button className="button" type="submit" disabled={busy}>{busy ? '正在提交…' : '修改密码'}</button>
    </form>}{back && !done && <a href={back}>返回工作台</a>}</main>;
}

function Access({ onLogin }: { onLogin: () => void }) { return <main className="connection-state"><h1>请使用对应账号登录</h1><p>管理、商家和社区服务按服务端授权开放。</p><button className="button" onClick={onLogin}>前往登录</button></main>; }

function Login({ allowRegistration, register, onSuccess }: { allowRegistration: boolean; register: boolean; onSuccess: () => Promise<void> }) {
  const [busy, setBusy] = useState(false); const [error, setError] = useState('');
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const form = new FormData(event.currentTarget); const body = Object.fromEntries(form.entries()); setBusy(true); setError('');
    try { if (register) { await api.post('/auth/register', body); await api.post('/auth/login', { username: body.username, password: body.password }); } else await api.post('/auth/login', body); await onSuccess(); }
    catch (e) { setError(e instanceof Error ? e.message : '登录失败'); } finally { setBusy(false); }
  }
  return <main className="auth-layout"><section className="auth-card">
    <div className="auth-brand"><img src="/mall/brand.svg" width="40" height="40" alt="" /><div><strong>澧沄臻品商城</strong><span>消费者 · 商家 · 门店 · 配送 · 平台</span></div></div>
    <h1>{register ? '注册消费者账号' : '账号登录'}</h1>
    <p className="auth-lead">{register ? '填写真实联系方式，方便社区配送与订单服务。' : '使用您的独立账号，进入对应的购物或经营空间。'}</p>
    <form onSubmit={submit} className="auth-form">
    <label className="auth-input"><span className="auth-input-label">账号</span><input name="username" autoComplete="username" required minLength={3} maxLength={64} placeholder="请输入账号" /></label>
    {register && <><label className="auth-input"><span className="auth-input-label">姓名</span><input name="name" autoComplete="name" required maxLength={80} placeholder="收货人姓名" /></label><label className="auth-input"><span className="auth-input-label">手机号码</span><input name="phone" autoComplete="tel" inputMode="tel" required maxLength={20} placeholder="用于配送联系" /></label></>}
    <label className="auth-input"><span className="auth-input-label">密码</span><input name="password" type="password" autoComplete={register ? 'new-password' : 'current-password'} required minLength={10} maxLength={128} placeholder={register ? '至少10个字符' : '请输入密码'} /></label>
    {register && <label className="auth-input"><span className="auth-input-label">推荐码</span><input name="referral_code" maxLength={64} placeholder="选填" /></label>}
    {register && <label className="consent"><input type="checkbox" required />我同意按订单及配送需要处理账号与收货信息，并已阅读<a href="#/service" target="_blank" rel="noreferrer">商城服务说明</a>。</label>}
    {error && <p className="error-box" role="alert">{error}</p>}<button className="button auth-submit" type="submit" disabled={busy}>{busy ? '正在处理…' : register ? '注册并登录' : '登录'}</button>
  </form>{allowRegistration && <p className="auth-switch">{register ? '已有账号？' : '第一次来？'} <a href={register ? '#/login' : '#/register'}>{register ? '前往登录' : '注册消费者账号'}</a></p>}<p className="auth-footnote">商家、门店与配送账号由平台开通；平台不会在客户端预置管理密码。</p></section></main>;
}
