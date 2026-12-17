/**
 * 平台端「经营总览」ECharts 图表区。
 *
 * 用法（在原经营总览页面中，数字卡片下方或替换数字卡片）：
 *   import OverviewCharts from './dashboard/OverviewCharts';
 *   <OverviewCharts />                       // 默认近30天、全部城市
 *   <OverviewCharts cityId={cityId} from="2026-11-01" to="2026-11-30" request={api.get} />
 *
 * request 可传入工程里共享的 api.get（会自动解包 data）；不传时用 fetch 携带会话 Cookie 请求 /mall-api。
 */
import { useEffect, useRef, useState } from 'react';
import * as echarts from 'echarts';
import { CHART_LAYOUT, deltaText, kpis, mountCharts } from './dashboardCharts.js';
import type { ChartController } from './dashboardCharts.js';
import './dashboard.css';

type Request = (path: string) => Promise<unknown>;

async function defaultRequest(path: string): Promise<unknown> {
  const response = await fetch('/mall-api' + path, { credentials: 'same-origin', headers: { Accept: 'application/json' } });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body?.error?.message || '请求未完成（' + response.status + '）');
  return body.data;
}

export interface OverviewChartsProps {
  request?: Request;
  cityId?: string;
  from?: string;
  to?: string;
}

export default function OverviewCharts({ request = defaultRequest, cityId = '', from = '', to = '' }: OverviewChartsProps) {
  const elements = useRef<Record<string, HTMLDivElement | null>>({});
  const controller = useRef<ChartController | null>(null);
  const [data, setData] = useState<unknown>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    const params = new URLSearchParams();
    if (from) params.set('from', from);
    if (to) params.set('to', to);
    if (cityId) params.set('city_id', cityId);
    setLoading(true);
    request('/admin/dashboard?' + params.toString())
      .then((value) => { if (alive) { setData(value); setError(''); } })
      .catch((reason: Error) => { if (alive) setError(reason.message || '图表数据读取失败'); })
      .finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, [request, cityId, from, to]);

  useEffect(() => {
    if (!data) return;
    if (controller.current) controller.current.update(data);
    else {
      const reduce = typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
      controller.current = mountCharts(echarts, elements.current, data, { animation: !reduce });
    }
  }, [data]);

  useEffect(() => () => { controller.current?.dispose(); controller.current = null; }, []);

  return (
    <div className="overview-charts">
      {error && <div className="notice error">{error}</div>}
      {data !== null && (
        <section className="kpis" aria-label="核心指标">
          {kpis(data).map((item) => {
            const tone = item.delta == null || item.delta === 0 ? '' : (item.delta > 0) !== item.lowerIsBetter ? ' up' : ' down';
            return (
              <div className="kpi" key={item.key}>
                <div className="kpi-label">{item.label}</div>
                <div className="kpi-value" title={item.text}>{item.text}</div>
                <div className={'kpi-delta' + tone}>{deltaText(item.delta)}</div>
              </div>
            );
          })}
        </section>
      )}
      <section className="grid" aria-busy={loading}>
        {CHART_LAYOUT.map((panel) => (
          <article key={panel.key} className={'panel' + (panel.wide ? ' wide' : '') + (panel.tall ? ' tall' : '')}>
            <h2>{panel.title}</h2>
            <p className="hint">{panel.hint}</p>
            <div className="chart" role="img" aria-label={panel.title} ref={(el) => { elements.current[panel.key] = el; }} />
          </article>
        ))}
      </section>
    </div>
  );
}
