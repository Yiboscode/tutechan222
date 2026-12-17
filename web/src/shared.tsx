import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
export type User = { id: string; username: string; name: string; role: string; permissions: string[]; [key: string]: any };
export type AppContextValue = { user: User | null; config: Record<string, any>; capabilities: Record<string, any>; cities: any[]; communities: any[]; refreshSession: () => Promise<void>; logout: () => Promise<void>; [key: string]: any };
export const AppContext = createContext<AppContextValue>({ user: null, config: {}, capabilities: {}, cities: [], communities: [], refreshSession: async () => {}, logout: async () => {} });
export function useApp() { return useContext(AppContext); }
export function toast(message: string, kind: 'success' | 'error' | 'info' = 'info') { window.dispatchEvent(new CustomEvent('mall-toast', { detail: { message, kind } })); }
export function Toasts() {
  const [messages, setMessages] = useState<{ id: number; message: string; kind: string }[]>([]);
  useEffect(() => { const listener = (event: Event) => { const detail = (event as CustomEvent).detail; const id = Date.now() + Math.random(); setMessages((v) => [...v, { id, ...detail }]); setTimeout(() => setMessages((v) => v.filter((m) => m.id !== id)), 5000); }; window.addEventListener('mall-toast', listener); return () => window.removeEventListener('mall-toast', listener); }, []);
  return <div className="toast-stack" aria-live="polite">{messages.map((m) => <div key={m.id} className={`toast toast-${m.kind}`}>{m.message}</div>)}</div>;
}
export function Money({ cents = 0, value, className = '' }: { cents?: number; value?: number; className?: string }) { return <span className={`money ${className}`}>¥{((value ?? cents) / 100).toFixed(2)}</span>; }
export function Status({ children, value }: { children?: ReactNode; value?: string }) { return <span className="status">{children || value}</span>; }
export function Panel({ children, title, className = '' }: { children?: ReactNode; title?: string; className?: string }) { return <section className={`panel ${className}`}>{title && <h2>{title}</h2>}{children}</section>; }
export function Empty({ children = '暂无记录', title }: { children?: ReactNode; title?: string }) { return <div className="empty-state">{title && <h3>{title}</h3>}<p>{children}</p></div>; }
export function Field({ label, children, error }: { label: string; children: ReactNode; error?: string }) { return <label className="field"><span>{label}</span>{children}{error && <small className="error-text">{error}</small>}</label>; }
export function Modal({ children, title, onClose, open = true }: { children: ReactNode; title: string; onClose: () => void; open?: boolean }) { if (!open) return null; return <div className="modal-backdrop" onClick={onClose}><section className="modal" role="dialog" aria-modal="true" aria-label={title} onClick={(e) => e.stopPropagation()}><header><h2>{title}</h2><button aria-label="关闭" onClick={onClose}>×</button></header>{children}</section></div>; }
export function DataTable({ headers, children }: { headers: string[]; children: ReactNode }) { return <div className="table-wrap"><table><thead><tr>{headers.map((h) => <th key={h}>{h}</th>)}</tr></thead><tbody>{children}</tbody></table></div>; }
