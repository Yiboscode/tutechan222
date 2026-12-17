import { cloneElement, isValidElement, useEffect, useId, useRef, useState, type FormEvent, type ReactElement, type ReactNode } from 'react';
import { api } from '../api';
import { toast } from '../shared';

export type Row = Record<string, any>;
export const list = (value: any): Row[] => Array.isArray(value) ? value : Array.isArray(value?.items) ? value.items : [];
export const money = (value: any) => `¥${(Number(value || 0) / 100).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
export const date = (value: any) => { if (!value) return '—'; const source = typeof value === 'number' && value < 1e12 ? value * 1000 : value; const parsed = new Date(source); return Number.isNaN(parsed.valueOf()) ? '—' : parsed.toLocaleString('zh-CN', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' }); };
export const idempotency = () => globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(36).slice(2)}`;
export const labels: Record<string, string> = { pending_payment: '待付款', paid: '已付款', shipped: '已发货', delivering: '配送中', delivered: '待确认收货', completed: '已完成', refund_pending: '售后处理中', refunded: '已退款', cancelled: '已取消', pending: '待审核', approved: '已审核', processing: '处理中', rejected: '已拒绝', active: '已生效', frozen: '已冻结', available: '可提现', paid_out: '已打款', posted: '已记账', requested: '已申请', queued: '待处理', unconfigured: '待配置', received: '已收货', fulfilled: '已履约', goods: '商品订单', water: '订水订单', gift: '赠水订单', individual: '个体执照', company: '公司执照' };
export function Status({ value }: { value: any }) { return <span className={`mf-status mf-status-${String(value || '').replace(/[^a-z_]/g, '')}`}>{labels[value] || value || '待处理'}</span>; }
export function Icon({ name, size = 22 }: { name: string; size?: number }) {
  const paths: Record<string, ReactNode> = {
    home: <><path d="m3 10 9-7 9 7v10H3Z" /><path d="M9 20v-7h6v7" /></>,
    bag: <><path d="M5 7h14l1 14H4Z" /><path d="M8 8V6a4 4 0 0 1 8 0v2" /></>,
    water: <path d="M12 2S5 10 5 15a7 7 0 0 0 14 0c0-5-7-13-7-13Zm-3 13a3 3 0 0 0 3 3" />,
    user: <><circle cx="12" cy="7" r="4" /><path d="M4 22v-3a8 8 0 0 1 16 0v3" /></>,
    orders: <><rect x="5" y="3" width="14" height="19" rx="2" /><path d="M9 8h6M9 12h6M9 16h4" /></>,
    location: <><path d="M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 1 1 16 0Z" /><circle cx="12" cy="10" r="3" /></>,
    arrow: <path d="m9 5 7 7-7 7" />,
    back: <path d="m15 5-7 7 7 7" />,
    search: <><circle cx="10" cy="10" r="7" /><path d="m15 15 7 7" /></>,
    truck: <><path d="M2 5h12v12H2Zm12 4h4l4 5v3h-8" /><circle cx="6" cy="18" r="2" /><circle cx="18" cy="18" r="2" /></>,
    leaf: <><path d="M20 3C4 2 1 16 10 20 21 22 22 9 20 3Z" /><path d="M5 22 17 7" /></>,
    close: <path d="m5 5 14 14M19 5 5 19" />,
    check: <path d="m4 12 5 5L20 5" />,
    gift: <><rect x="3" y="8" width="18" height="5" rx="1" /><path d="M5 13v8h14v-8M12 8v13M12 8S10.5 3 8 3.5 6.5 8 12 8Zm0 0s1.5-5 4-4.5S17.5 8 12 8Z" /></>,
    team: <><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20a6.5 6.5 0 0 1 13 0" /><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18.5 14a6 6 0 0 1 3 6" /></>,
    doc: <><path d="M6 3h9l4 4v14H6Z" /><path d="M14 3v5h5M9 12h7M9 16h5" /></>,
    wallet: <><rect x="3" y="6" width="18" height="14" rx="2" /><path d="M3 10h18M16 15h2" /><path d="M6 6V4h11v2" /></>,
    pay: <><rect x="3" y="5" width="18" height="14" rx="2" /><path d="M3 10h18M7 15h4" /></>,
    box: <><path d="M4 7.5 12 3l8 4.5v9L12 21l-8-4.5Z" /><path d="m4 7.5 8 4.5 8-4.5M12 12v9" /></>,
    refund: <><path d="M4 12a8 8 0 1 0 2.4-5.7L4 8.5" /><path d="M4 3.5v5h5M9.5 12.5h5M12 10v5" /></>,
    shop: <><path d="M4 9h16l-1.5-5h-13Z" /><path d="M5 9v11h14V9M9 20v-6h6v6" /></>,
    lock: <><rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4" /></>,
    help: <><circle cx="12" cy="12" r="9" /><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .9-1 1.7M12 17h.01" /></>,
  };
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name] || paths.orders}</svg>;
}
export function Panel({ title, eyebrow, children, action, className = '' }: { title?: string; eyebrow?: string; children: ReactNode; action?: ReactNode; className?: string }) { return <section className={`mf-panel ${className}`}>{(title || action) && <div className="mf-panel-head"><div>{eyebrow && <p className="mf-eyebrow">{eyebrow}</p>}{title && <h2>{title}</h2>}</div>{action}</div>}{children}</section>; }
export function Empty({ children, action }: { children: ReactNode; action?: ReactNode }) { return <div className="mf-empty"><span className="mf-empty-icon"><Icon name="box" size={40} /></span><p>{children}</p>{action}</div>; }
export function Notice({ children, tone = 'info' }: { children: ReactNode; tone?: string }) { return <div className={`mf-notice mf-notice-${tone}`} role={tone === 'error' ? 'alert' : 'note'}>{children}</div>; }
export function Button({ children, onClick, disabled, busy, variant = 'primary', type = 'button', className = '' }: { children: ReactNode; onClick?: () => void; disabled?: boolean; busy?: boolean; variant?: string; type?: 'button' | 'submit'; className?: string }) { return <button type={type} className={`mf-btn mf-btn-${variant} ${className}`} disabled={disabled || busy} onClick={onClick} aria-busy={busy || undefined}>{busy ? '处理中…' : children}</button>; }
export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) { const control = isValidElement(children) ? cloneElement(children as ReactElement<{ 'aria-label'?: string }>, { 'aria-label': label }) : children; return <label className="mf-field"><span>{label}</span><span className="mf-field-control">{control}</span>{hint && <small>{hint}</small>}</label>; }
export function Sheet({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null); const label = useId();
  useEffect(() => { const old = document.activeElement as HTMLElement | null; const overflow = document.body.style.overflow; document.body.style.overflow = 'hidden'; ref.current?.focus(); const key = (event: KeyboardEvent) => { if (event.key === 'Escape') onClose(); if (event.key === 'Tab') { const nodes = ref.current?.querySelectorAll<HTMLElement>('button:not(:disabled), a[href], input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex="0"]'); if (!nodes?.length) return; const first = nodes[0], last = nodes[nodes.length - 1]; if (event.shiftKey && (document.activeElement === first || document.activeElement === ref.current)) { event.preventDefault(); last.focus(); } else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); } } }; document.addEventListener('keydown', key); return () => { document.body.style.overflow = overflow; document.removeEventListener('keydown', key); old?.focus?.(); }; }, []);
  return <div className="mf-overlay" onClick={onClose}><div ref={ref} className="mf-sheet" role="dialog" aria-modal="true" aria-labelledby={label} tabIndex={-1} onClick={e => e.stopPropagation()}><div className="mf-sheet-head"><h2 id={label}>{title}</h2><button className="mf-icon-btn" aria-label="关闭弹窗" onClick={onClose}><Icon name="close" /></button></div>{children}</div></div>;
}
export function useResource<T = any>(path: string | null, initial: T) {
  const [data, setData] = useState<T>(initial); const [loading, setLoading] = useState(Boolean(path)); const [error, setError] = useState(''); const [version, setVersion] = useState(0);
  useEffect(() => { let alive = true; if (!path) { setLoading(false); return; } setLoading(true); setError(''); api.get<T>(path).then(value => { if (alive) setData(value); }).catch((e: any) => { if (alive) setError(e?.message || '暂时无法加载，请稍后重试'); }).finally(() => { if (alive) setLoading(false); }); return () => { alive = false; }; }, [path, version]);
  return { data, loading, error, reload: () => setVersion(v => v + 1), setData };
}
export function LoadState({ resource }: { resource: { loading: boolean; error: string; reload: () => void } }) { return resource.loading ? <div className="mf-loading" role="status">正在加载…</div> : resource.error ? <Notice tone="error">{resource.error} <button className="mf-text-btn" onClick={resource.reload}>重试</button></Notice> : null; }
export function useTask() {
  const [busy, setBusy] = useState(false); const [error, setError] = useState('');
  async function run(fn: () => Promise<unknown>, success?: string) { if (busy) return false; setBusy(true); setError(''); try { await fn(); if (success) toast(success); return true; } catch (e: any) { const message = e?.message || '操作未完成，请重试'; setError(message); toast(message); return false; } finally { setBusy(false); } }
  return { busy, error, run };
}
export function SubmitForm({ onSubmit, children, className = '' }: { onSubmit: () => void; children: ReactNode; className?: string }) { return <form className={`mf-form ${className}`} onSubmit={(e: FormEvent) => { e.preventDefault(); onSubmit(); }}>{children}</form>; }
export function Quantity({ value, max, onChange, disabled }: { value: number; max?: number; onChange: (n: number) => void; disabled?: boolean }) { return <div className="mf-quantity"><button type="button" aria-label="减少数量" disabled={disabled || value <= 1} onClick={() => onChange(value - 1)}>−</button><output aria-label="数量">{value}</output><button type="button" aria-label="增加数量" disabled={disabled || (max !== undefined && value >= max)} onClick={() => onChange(value + 1)}>+</button></div>; }
export function Cover({ media, name, className = '' }: { media: any; name: string; className?: string }) { return media?.url ? <img className={`mf-cover ${className}`} src={media.url} alt={name} loading="lazy" decoding="async" /> : <div className={`mf-cover mf-cover-empty ${className}`} role="img" aria-label={`${name}暂无图片`}><Icon name="box" size={40} /><span>暂无实拍图</span></div>; }
/** Price with a large integer part, as shopping lists conventionally show it. */
export function Price({ cents, className = '' }: { cents: any; className?: string }) { const [whole, part] = (Number(cents || 0) / 100).toFixed(2).split('.'); return <span className={`mf-price-tag ${className}`}><small>¥</small><b>{Number(whole).toLocaleString('zh-CN')}</b><small>.{part}</small></span>; }
export const enabled = (value: any) => value === true || value?.configured === true || value?.enabled === true;
export function cents(value: string) { if (!/^\d+(\.\d{1,2})?$/.test(value)) throw new Error('请输入有效金额，最多两位小数'); const [whole, decimal = ''] = value.split('.'); const amount = Number(whole) * 100 + Number(decimal.padEnd(2, '0')); if (!Number.isSafeInteger(amount) || amount <= 0) throw new Error('金额必须大于零'); return amount; }
export function downloadCsv(path: string) { const anchor = document.createElement('a'); anchor.href = `/mall-api${path}`; anchor.download = ''; anchor.click(); }
