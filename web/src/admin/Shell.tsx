import React, {useEffect, useRef, useState} from 'react';
import {useApp} from '../shared';
import './theme.css';

/**
 * Console layout shared by the platform and merchant workbenches.
 * Layout convention: fixed top navbar, a narrow dark primary column with
 * module groups, a white secondary column listing the pages of the active
 * group, a breadcrumb strip and a white content panel. Only presentation
 * lives here; routing stays hash based (#/admin/<page>, #/merchant/<page>).
 */
export type NavGroup = {key: string; label: string; icon: string; items: [string, string][]};

const iconPaths: Record<string, React.ReactNode> = {
  home: <><path d="M3 10.5 12 3l9 7.5"/><path d="M5 9v11h14V9"/><path d="M10 20v-6h4v6"/></>,
  goods: <><path d="M4 7.5 12 3l8 4.5v9L12 21l-8-4.5Z"/><path d="m4 7.5 8 4.5 8-4.5M12 12v9"/></>,
  partners: <><path d="M3 20v-9l4-4h10l4 4v9Z"/><path d="M3 11h18M9 20v-5h6v5"/></>,
  orders: <><rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 8h6M9 12h6M9 16h3"/></>,
  finance: <><rect x="3" y="6" width="18" height="13" rx="2"/><path d="M3 10h18M16 15h2"/></>,
  users: <><circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14a6 6 0 0 1 3.5 6"/></>,
  system: <><circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1"/></>,
  shop: <><path d="M4 9h16l-1.5-5h-13Z"/><path d="M5 9v11h14V9M9 20v-6h6v6"/></>,
  water: <path d="M12 3s-6 7-6 11a6 6 0 0 0 12 0c0-4-6-11-6-11Z"/>,
  fold: <><path d="M4 6h16M4 12h10M4 18h16"/><path d="m20 9-3 3 3 3"/></>,
  unfold: <><path d="M4 6h16M10 12h10M4 18h16"/><path d="m4 9 3 3-3 3"/></>,
  caret: <path d="m6 9 6 6 6-6"/>,
};
export function ConsoleIcon({name, size = 18}: {name: string; size?: number}) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{iconPaths[name] || iconPaths.orders}</svg>;
}

function UserMenu({name, username}: {name: string; username: string}) {
  const app = useApp() as any;
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const outside = (event: MouseEvent) => { if (!ref.current?.contains(event.target as Node)) setOpen(false); };
    const key = (event: KeyboardEvent) => { if (event.key === 'Escape') setOpen(false); };
    document.addEventListener('mousedown', outside); document.addEventListener('keydown', key);
    return () => { document.removeEventListener('mousedown', outside); document.removeEventListener('keydown', key); };
  }, [open]);
  const logout = async () => { setOpen(false); if (!confirm('确认退出登录？')) return; await app.logout?.(); };
  return <div className="am-user" ref={ref}>
    <button type="button" className="am-user-trigger" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(v => !v)}>
      <span className="am-user-avatar" aria-hidden="true">{(name || username || '我').slice(0, 1)}</span>
      <span className="am-user-name">{name || username}</span>
      <ConsoleIcon name="caret" size={14}/>
    </button>
    {open && <div className="am-user-menu" role="menu">
      <div className="am-user-meta"><strong>{name || username}</strong><small>{username}</small></div>
      <a role="menuitem" href="#/account" onClick={() => setOpen(false)}>账户与安全</a>
      <button role="menuitem" type="button" onClick={() => void logout()}>退出登录</button>
    </div>}
  </div>;
}

export function ConsoleShell({base, product, groups, page, description, children}: {base: string; product: string; groups: NavGroup[]; page: string; description?: string; children: React.ReactNode}) {
  const app = useApp() as any;
  const activeGroup = groups.find(g => g.items.some(([key]) => key === page)) || groups[0];
  const activeItem = activeGroup.items.find(([key]) => key === page) || activeGroup.items[0];
  const [focusGroup, setFocusGroup] = useState(activeGroup.key);
  const [collapsed, setCollapsed] = useState(() => { try { return sessionStorage.getItem('mall:console-collapsed') === '1'; } catch { return false; } });
  useEffect(() => setFocusGroup(activeGroup.key), [activeGroup.key]);
  useEffect(() => { try { sessionStorage.setItem('mall:console-collapsed', collapsed ? '1' : '0'); } catch { /* optional preference */ } }, [collapsed]);
  useEffect(() => { document.title = `${activeItem[1]} · ${product} · 澧沄臻品商城`; }, [activeItem[1], product]);
  const shown = groups.find(g => g.key === focusGroup) || activeGroup;
  // A module with one page needs no page column; its title is already in the breadcrumb and page header.
  const single = shown.items.length <= 1;
  const pickGroup = (group: NavGroup) => {
    setFocusGroup(group.key);
    // Groups with a single page behave like a direct link (as the home entry does).
    if (group.items.length === 1 || collapsed) location.hash = `#/${base}/${group.items[0][0]}`;
  };
  return <div className={`am-workbench${collapsed ? ' is-collapsed' : ''}${!collapsed && single ? ' is-single' : ''}`}>
    <header className="am-navbar">
      <a className="am-logo" href={`#/${base}/${groups[0].items[0][0]}`}>
        <span className="am-logo-mark" aria-hidden="true"><ConsoleIcon name="goods" size={16}/></span>
        <span className="am-logo-text">澧沄臻品商城</span>
        <span className="am-logo-tag">{product}</span>
      </a>
      <button type="button" className="am-fold" aria-label={collapsed ? '展开菜单' : '收起菜单'} aria-pressed={collapsed} onClick={() => setCollapsed(v => !v)}><ConsoleIcon name={collapsed ? 'unfold' : 'fold'}/></button>
      <div className="am-navbar-right">
        <UserMenu name={app.user?.name || ''} username={app.user?.username || ''}/>
      </div>
    </header>
    <aside className="am-sidebar" aria-label={`${product}菜单`}>
      <nav className="am-nav-primary" aria-label="功能模块">
        {groups.map(group => <button type="button" key={group.key} className={`${group.key === activeGroup.key ? 'is-active' : ''}${group.key === shown.key ? ' is-open' : ''}`} aria-current={group.key === activeGroup.key ? 'true' : undefined} onClick={() => pickGroup(group)} title={group.label}>
          <ConsoleIcon name={group.icon}/><span>{group.label}</span>
        </button>)}
      </nav>
      {!collapsed && !single && <nav className="am-nav-secondary" aria-label={`${shown.label}页面`}>
        <p className="am-nav-title">{shown.label}</p>
        {shown.items.map(([key, title]) => <a key={key} href={`#/${base}/${key}`} className={key === page ? 'active' : ''} aria-current={key === page ? 'page' : undefined}>{title}</a>)}
      </nav>}
    </aside>
    <div className="am-main">
      <div className="am-breadcrumb" aria-label="当前位置"><span>{product}</span><i aria-hidden="true">/</i><span>{activeGroup.label}</span><i aria-hidden="true">/</i><strong>{activeItem[1]}</strong></div>
      <main className="am-content">
        <div className="am-page-header"><div><h1>{activeItem[1]}</h1>{description && <p>{description}</p>}</div></div>
        {children}
      </main>
    </div>
  </div>;
}
