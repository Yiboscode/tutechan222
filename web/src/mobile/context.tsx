import { createContext, useContext } from 'react';
import type { Row } from './ui';

export type MobileState = { user: Row | null; config: Row; capabilities: Row; cities: Row[]; communities: Row[]; refreshSession: () => Promise<unknown> | unknown; city: string; setCity: (city: string) => void; page: string; params: URLSearchParams; go: (page: string, values?: Record<string, string>) => void; cartReload: () => void; cartCount: number };
export const MobileContext = createContext<MobileState | null>(null);
export function useMobile() { const value = useContext(MobileContext); if (!value) throw new Error('MobileContext unavailable'); return value; }
