import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useApp } from './shared';
import { MobileContext } from './mobile/context';
import { Button, Empty, Icon, list, useResource, type Row } from './mobile/ui';
import { Addresses, Cart, Catalog, Checkout, OrderDetail, Orders, ProductDetail, Water } from './mobile/commerce';
import { Account, Marketing, Wallet } from './mobile/account';
import { Delivery, DeliveryMap, StoreHome, StoreOrders, StoreProfile, StoreCustomers } from './mobile/operations';
import './Mobile.css';

function readRoute() { const value = window.location.hash.replace(/^#\/?/, '').split('?'); const parts = value[0].split('/'); return { page: parts[0] === 'mobile' ? parts[1] || 'home' : 'home', params: new URLSearchParams(value[1] || '') }; }

export default function Mobile() {
  const app = useApp() as any; const user = (app.user || null) as Row | null;
  const [route, setRoute] = useState(readRoute); const [city, setCityState] = useState(''); const [checkoutItems, setCheckoutItems] = useState<Row[] | null>(null);
  const setCity = useCallback((value: string) => { setCityState(value); try { localStorage.setItem('mall:selected-city', value || '*'); } catch { /* Browsing still works when preference storage is unavailable. */ } }, []);
  const cityInitialized = useRef(false);
  const cart = useResource<Row>(user && ['user', 'admin'].includes(user.role) ? '/cart' : null, { items: [] });
  useEffect(() => { const change = () => { setRoute(readRoute()); window.scrollTo({ top: 0 }); }; window.addEventListener('hashchange', change); return () => window.removeEventListener('hashchange', change); }, []);
  useEffect(() => { if (!cityInitialized.current && app.cities?.length) { let saved: string | null = null; try { saved = localStorage.getItem('mall:selected-city'); } catch { /* Preferences are optional. */ } const available = (id: string | undefined | null) => app.cities.some((item: Row) => item.id === id); const fallback = available(user?.city_id) ? user?.city_id : app.cities.find((item: Row) => item.name === '张家界')?.id || app.cities[0].id; setCityState(saved === '*' ? '' : available(saved) ? saved! : fallback); cityInitialized.current = true; } }, [app.cities, user?.city_id]);
  useEffect(() => { const begin = (event: Event) => setCheckoutItems((event as CustomEvent<Row[]>).detail); window.addEventListener('mall:checkout', begin); return () => window.removeEventListener('mall:checkout', begin); }, []);
  const go = (page: string, values?: Record<string, string>) => { const query = values ? `?${new URLSearchParams(values).toString()}` : ''; window.location.hash = `/mobile/${page}${query}`; };
  const store = user?.role === 'store'; const rider = user?.role === 'rider';
  const page = route.page === 'store' || (route.page === 'home' && store) ? 'store-home' : route.page === 'home' && rider ? 'delivery' : route.page;
  // Consumer tabs follow the 首页/分类/购物车/我的 shopping convention, with 订水 taking the second slot so bucket water stays one tap away.
  const navigation = store ? [['store-home', 'home', '门店'], ['store-orders', 'orders', '小区订单'], ['store-water', 'water', '订水'], ['wallet', 'wallet', '收益'], ['account', 'user', '我的']] : rider ? [['delivery', 'truck', '接单'], ['delivery-records', 'orders', '记录'], ['delivery-map', 'location', '导航'], ['account', 'user', '我的']] : [['home', 'home', '首页'], ['water', 'water', '订水'], ['cart', 'bag', '购物车'], ['account', 'user', '我的']];
  const title: Record<string, string> = { home: '澧沄臻品商城', detail: '商品详情', cart: '购物车', orders: '我的订单', order: '订单详情', water: '社区订水', addresses: '收货地址', wallet: '收益与提现', marketing: '我的推广团队', account: '个人中心', 'store-home': '社区门店', 'store-orders': '小区订单', 'store-water': '门店订水', 'store-profile': '经营资料', 'store-customers': '平台客户', delivery: '配送工作台', 'delivery-records': '配送记录', 'delivery-map': '路线与定位' };
  const protectedPage = !['home', 'detail'].includes(page); const storePage = page.startsWith('store-'); const riderPage = page.startsWith('delivery');
  const denied = (storePage && !store && user?.role !== 'admin') || (riderPage && !rider && user?.role !== 'admin');
  const cartCount = list(cart.data).reduce((sum, item) => sum + Number(item.quantity || 0), 0);
  const value = useMemo(() => ({ user, config: app.config || {}, capabilities: app.capabilities || {}, cities: list(app.cities), communities: list(app.communities), refreshSession: app.refreshSession, city, setCity, page, params: route.params, go, cartReload: cart.reload, cartCount }), [user, app.config, app.capabilities, app.cities, app.communities, app.refreshSession, city, page, route.params, cartCount]);
  const active = (target: string) => target === page || (target === 'orders' && page === 'order') || (target === 'store-home' && ['store-profile', 'store-customers'].includes(page)) || (target === 'account' && !store && !rider && ['orders', 'order', 'addresses', 'wallet', 'marketing'].includes(page));
  const isTab = navigation.some(([key]) => key === page);
  // Pages with their own fixed action bar hide the tab bar, as product detail does in the mall app convention.
  const hideTabbar = page === 'detail';
  let content;
  if (protectedPage && !user) content = <Empty action={<a className="mf-btn mf-btn-primary" href="#/login">登录或注册</a>}>登录后查看自己的订单、地址和权益。</Empty>;
  else if (denied) content = <Empty action={<Button onClick={() => go('home')}>返回我的首页</Button>}>当前账号没有该角色的操作权限。</Empty>;
  else switch (page) {
    case 'home': content = <Catalog />; break;
    case 'detail': content = <ProductDetail />; break;
    case 'cart': content = <Cart />; break;
    case 'orders': content = <Orders />; break;
    case 'order': content = <OrderDetail />; break;
    case 'water': case 'store-water': content = <Water store={page === 'store-water'} />; break;
    case 'addresses': content = <Addresses />; break;
    case 'wallet': content = <Wallet />; break;
    case 'marketing': content = <Marketing />; break;
    case 'store-home': content = <StoreHome />; break;
    case 'store-orders': content = <StoreOrders />; break;
    case 'store-profile': content = <StoreProfile />; break;
    case 'store-customers': content = <StoreCustomers />; break;
    case 'delivery': case 'delivery-records': content = <Delivery records={page === 'delivery-records'} />; break;
    case 'delivery-map': content = <DeliveryMap />; break;
    case 'account': content = <Account />; break;
    default: content = <Empty action={<Button onClick={() => go('home')}>回到首页</Button>}>页面不存在。</Empty>;
  }
  return <MobileContext.Provider value={value}><div className={`mf-shell mf-page-${page}${hideTabbar ? ' mf-no-tabbar' : ''}`}><a href="#mf-content" className="mf-skip" onClick={event => { event.preventDefault(); document.getElementById('mf-content')?.focus(); }}>跳到主要内容</a>{page === 'home' && !store && !rider ? <h1 className="mf-sr-only">{title.home}</h1> : <header className="mf-navbar">{!isTab ? <button className="mf-nav-back" onClick={() => window.history.length > 1 ? window.history.back() : go('home')} aria-label="返回上一页"><Icon name="back" /></button> : <span className="mf-nav-back" aria-hidden="true" />}<h1>{title[page] || '澧沄臻品商城'}</h1>{rider ? <span className="mf-role-tag">配送员</span> : store ? <span className="mf-role-tag">门店</span> : <span className="mf-nav-back" aria-hidden="true" />}</header>}<main id="mf-content" className="mf-main" tabIndex={-1}>{content}</main>{!hideTabbar && <nav className="mf-bottom-nav" aria-label={store ? '门店导航' : rider ? '配送导航' : '消费者导航'}>{navigation.map(([key, icon, label]) => <button key={key} onClick={() => go(key)} className={active(key) ? 'is-active' : ''} aria-current={active(key) ? 'page' : undefined}><span className="mf-nav-icon"><Icon name={icon} />{key === 'cart' && cartCount > 0 && <span className="mf-nav-dot">{cartCount > 99 ? '99+' : cartCount}</span>}</span><span>{label}</span></button>)}</nav>}{checkoutItems && <Checkout items={checkoutItems} onClose={() => setCheckoutItems(null)} onComplete={() => { setCheckoutItems(null); cart.reload(); go('orders'); }} />}</div></MobileContext.Provider>;
}
