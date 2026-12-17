export interface ChartPanel { key: string; title: string; hint: string; wide?: boolean; tall?: boolean }
export interface KpiItem { key: string; label: string; value: number; text: string; delta: number | null; lowerIsBetter: boolean }
export interface ChartController { update(data: unknown): void; resize(): void; dispose(): void }
export const CHART_LAYOUT: ChartPanel[];
export const CHART_KEYS: string[];
export const COLORS: string[];
export function kpis(data: unknown): KpiItem[];
export function deltaText(value: number | null): string;
export function money(cents: number): string;
export function buildOptions(data: unknown, animation?: boolean): Record<string, unknown>;
export function mountCharts(echarts: unknown, elements: Record<string, HTMLElement | null>, data: unknown, options?: { animation?: boolean }): ChartController;
