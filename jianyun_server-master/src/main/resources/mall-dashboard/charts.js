/*
 * 经营总览图表（ECharts 6）。
 *
 * 纯配置模块：不直接引用 echarts 包，由调用方传入 echarts 对象，因此同一份文件可用于
 *   - 后端自带的图表页 /mall-api/console/dashboard（window.echarts）
 *   - 管理后台 React 工程（import * as echarts from 'echarts'）
 * 数据来自 GET /mall-api/admin/dashboard，金额均为“分”。
 */

export const COLORS = ['#155BD4', '#0E8C8C', '#5E8C3A', '#D99A00', '#C8553D', '#7A5CC8', '#2BA3C9', '#8C6A4E', '#4F6D7A', '#B5838D'];
const INK = '#1B2430';
const MUTED = '#6B7785';
const LINE = '#E3E8E7';
const FONT = '"PingFang SC","HarmonyOS Sans SC","Microsoft YaHei",sans-serif';
const NUM_FONT = 'Bahnschrift,"DIN Alternate","Helvetica Neue",Arial,sans-serif';
const STATUS_COLORS = {
  pending_payment: '#D99A00', paid: '#2BA3C9', shipped: '#155BD4', delivering: '#7A5CC8', delivered: '#0E8C8C',
  completed: '#5E8C3A', refund_pending: '#B5838D', refunded: '#C8553D', cancelled: '#A8B2BD',
};
const KIND_COLORS = { goods: '#155BD4', water: '#2BA3C9', ticket: '#0E8C8C', gift: '#5E8C3A' };

/** Panels in display order; `wide` panels span the full row. */
export const CHART_LAYOUT = [
  { key: 'trend', title: '销售趋势', hint: '实付、完成与退款金额，柱为支付订单数', wide: true, tall: true },
  { key: 'status', title: '订单状态分布', hint: '统计区间内新建订单' },
  { key: 'kind', title: '订单类型构成', hint: '商城商品、社区订水、水票与满赠' },
  { key: 'allocation', title: '分账构成', hint: '区间内已结算订单的分配金额' },
  { key: 'products', title: '热销商品 TOP10', hint: '按已付款且未退款的销量' },
  { key: 'sellers', title: '推广业绩 TOP10', hint: '计入业务员名下的实付金额' },
  { key: 'cities', title: '城市销售对比', hint: '实付金额与订单数' },
  { key: 'hourly', title: '下单时段分布', hint: '按下单时间（北京时间）' },
  { key: 'growth', title: '新增用户与送水', hint: '新增注册、订水桶数与水票核销' },
];
export const CHART_KEYS = CHART_LAYOUT.map((x) => x.key);

export function yuan(cents) { return Math.round(Number(cents || 0)) / 100; }

export function money(cents) {
  return '¥' + yuan(cents).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export function compact(value) {
  const n = Number(value || 0);
  const a = Math.abs(n);
  if (a >= 1e8) return (n / 1e8).toFixed(2).replace(/\.?0+$/, '') + '亿';
  if (a >= 1e4) return (n / 1e4).toFixed(1).replace(/\.0$/, '') + '万';
  return String(Math.round(n * 100) / 100);
}

function truncate(text, size) {
  const value = String(text || '');
  return value.length > size ? value.slice(0, size - 1) + '…' : value;
}

function rgba(hex, alpha) {
  const n = parseInt(hex.slice(1), 16);
  return 'rgba(' + ((n >> 16) & 255) + ',' + ((n >> 8) & 255) + ',' + (n & 255) + ',' + alpha + ')';
}

function vertical(color) {
  return { type: 'linear', x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: rgba(color, 0.32) }, { offset: 1, color: rgba(color, 0.02) }] };
}

function horizontal(from, to) {
  return { type: 'linear', x: 0, y: 0, x2: 1, y2: 0, colorStops: [{ offset: 0, color: from }, { offset: 1, color: to }] };
}

function tooltipText(value) {
  const entities = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  return String(value ?? '').replace(/[&<>"']/g, (character) => entities[character]);
}

function tooltipBase() {
  return {
    backgroundColor: '#fff', borderColor: LINE, borderWidth: 1, padding: [8, 12],
    textStyle: { color: INK, fontSize: 12 },
    extraCssText: 'box-shadow:0 8px 24px rgba(27,36,48,.12);border-radius:8px;',
  };
}

function base(animation) {
  return { color: COLORS, animation, animationDuration: 500, textStyle: { fontFamily: FONT, color: INK } };
}

function withEmpty(option, isEmpty) {
  if (isEmpty) {
    option.graphic = [{ type: 'text', left: 'center', top: 'middle', silent: true, style: { text: '所选区间暂无数据', fill: MUTED, fontSize: 13 } }];
  }
  return option;
}

function line(name, data, color, extra) {
  return Object.assign({ name, type: 'line', smooth: true, showSymbol: false, symbolSize: 6, data, lineStyle: { width: 2, color }, itemStyle: { color }, emphasis: { focus: 'series' } }, extra || {});
}

function axisTooltip(formatters) {
  return Object.assign(tooltipBase(), {
    trigger: 'axis',
    axisPointer: { type: 'line', lineStyle: { color: '#9FB0C0', type: 'dashed' } },
    formatter(params) {
      const list = Array.isArray(params) ? params : [params];
      if (!list.length) return '';
      const rows = list.map((p) => {
        const format = formatters[p.seriesName] || ((v) => v);
        return p.marker + tooltipText(p.seriesName) + '<span style="float:right;margin-left:18px;font-family:' + NUM_FONT + '">' + tooltipText(format(p.value)) + '</span>';
      });
      return '<div style="font-weight:600;margin-bottom:4px">' + tooltipText(list[0].axisValueLabel) + '</div>' + rows.join('<br/>');
    },
  });
}

const yuanText = (v) => '¥' + Number(v || 0).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const countText = (unit) => (v) => Number(v || 0).toLocaleString('zh-CN') + ' ' + unit;

function valueAxis(name, extra) {
  return Object.assign({
    type: 'value', name, nameTextStyle: { color: MUTED, align: 'left' },
    axisLabel: { color: MUTED, formatter: compact }, splitLine: { lineStyle: { color: LINE, type: 'dashed' } },
  }, extra || {});
}

function categoryAxis(data, extra) {
  return Object.assign({
    type: 'category', data, axisTick: { show: false }, axisLine: { lineStyle: { color: LINE } }, axisLabel: { color: MUTED },
  }, extra || {});
}

/* ------------------------------------------------------------------ builders */

function trend(d, animation) {
  const rows = d.trend || [];
  const option = Object.assign(base(animation), {
    legend: { top: 0, left: 0, icon: 'roundRect', itemWidth: 14, itemHeight: 4, textStyle: { color: MUTED } },
    grid: { left: 8, right: 8, top: 48, bottom: 40, containLabel: true },
    toolbox: { right: 4, top: -4, itemSize: 14, iconStyle: { borderColor: MUTED },
      feature: { magicType: { type: ['line', 'bar'], title: { line: '切换为折线', bar: '切换为柱状' } }, saveAsImage: { title: '保存为图片', name: '销售趋势' } } },
    tooltip: axisTooltip({ '实付金额': yuanText, '完成金额': yuanText, '退款金额': yuanText, '支付订单': countText('笔') }),
    dataZoom: rows.length > 31
      ? [{ type: 'inside', start: Math.max(0, 100 - (31 / rows.length) * 100), end: 100 }, { type: 'slider', height: 14, bottom: 6, borderColor: LINE, fillerColor: 'rgba(21,91,212,.10)', handleSize: '120%', showDetail: false }]
      : [{ type: 'inside' }],
    xAxis: categoryAxis(rows.map((x) => x.day.slice(5)), { boundaryGap: true }),
    yAxis: [valueAxis('金额（元）'), valueAxis('订单（笔）', { minInterval: 1, splitLine: { show: false }, nameTextStyle: { color: MUTED, align: 'right' } })],
    series: [
      line('实付金额', rows.map((x) => yuan(x.paid_cents)), '#155BD4', {
        lineStyle: { width: 3, color: '#155BD4' }, areaStyle: { color: vertical('#155BD4') }, z: 3,
        markPoint: { symbol: 'pin', symbolSize: 42, itemStyle: { color: '#155BD4' }, label: { fontSize: 10, formatter: (p) => compact(p.value) }, data: [{ type: 'max', name: '最高' }] },
      }),
      line('完成金额', rows.map((x) => yuan(x.completed_cents)), '#0E8C8C'),
      line('退款金额', rows.map((x) => yuan(x.refunded_cents)), '#C8553D', { lineStyle: { width: 2, type: 'dashed', color: '#C8553D' } }),
      { name: '支付订单', type: 'bar', yAxisIndex: 1, barMaxWidth: 12, data: rows.map((x) => x.paid_orders), itemStyle: { color: 'rgba(94,140,58,.45)', borderRadius: [3, 3, 0, 0] } },
    ],
  });
  return withEmpty(option, !rows.some((x) => x.order_count || x.paid_cents));
}

function status(d, animation) {
  const rows = d.status_distribution || [];
  const total = rows.reduce((n, x) => n + x.count, 0);
  const option = Object.assign(base(animation), {
    tooltip: Object.assign(tooltipBase(), { trigger: 'item', formatter: (p) => p.marker + tooltipText(p.name) + '：' + p.value + ' 笔（' + p.percent + '%）' }),
    legend: { type: 'scroll', bottom: 0, icon: 'circle', itemWidth: 8, itemHeight: 8, textStyle: { color: MUTED } },
    title: { text: String(total), subtext: '笔订单', left: 'center', top: '34%', itemGap: 2,
      textStyle: { fontFamily: NUM_FONT, fontSize: 26, fontWeight: 600, color: INK }, subtextStyle: { color: MUTED, fontSize: 12 } },
    series: [{
      type: 'pie', radius: ['50%', '72%'], center: ['50%', '44%'], avoidLabelOverlap: true, label: { show: false },
      itemStyle: { borderColor: '#fff', borderWidth: 2, borderRadius: 6 },
      data: rows.map((x) => ({ name: x.label, value: x.count, itemStyle: { color: STATUS_COLORS[x.status] } })),
    }],
  });
  return withEmpty(option, !total);
}

function kind(d, animation) {
  const rows = d.kind_distribution || [];
  const option = Object.assign(base(animation), {
    tooltip: Object.assign(tooltipBase(), {
      trigger: 'item',
      formatter: (p) => p.marker + tooltipText(p.name) + '<br/>订单 ' + p.value + ' 笔（' + p.percent + '%）<br/>实付 ' + money(p.data.cents),
    }),
    series: [{
      type: 'pie', roseType: 'radius', radius: ['16%', '70%'], center: ['50%', '50%'],
      itemStyle: { borderColor: '#fff', borderWidth: 2, borderRadius: 6 },
      label: { color: INK, formatter: '{b}\n{c} 笔' }, labelLine: { length: 8, length2: 8 },
      data: rows.map((x) => ({ name: x.label, value: x.count, cents: x.paid_cents, itemStyle: { color: KIND_COLORS[x.kind] } })),
    }],
  });
  return withEmpty(option, !rows.length);
}

function allocation(d, animation) {
  const rows = (d.allocation || []).filter((x) => x.cents > 0);
  const option = Object.assign(base(animation), {
    tooltip: Object.assign(tooltipBase(), { trigger: 'item', formatter: (p) => p.marker + tooltipText(p.name) + '<br/>' + money(p.data.cents) + '（' + p.percent + '%）' }),
    legend: { type: 'scroll', bottom: 0, icon: 'circle', itemWidth: 8, itemHeight: 8, textStyle: { color: MUTED } },
    series: [{
      type: 'pie', radius: ['0%', '66%'], center: ['50%', '44%'], minAngle: 3,
      itemStyle: { borderColor: '#fff', borderWidth: 2 },
      label: { color: INK, formatter: '{b}\n{d}%' }, labelLine: { length: 6, length2: 6 },
      data: rows.map((x) => ({ name: x.label, value: yuan(x.cents), cents: x.cents })),
    }],
  });
  return withEmpty(option, !rows.length);
}

function ranking(rows, labels, values, formatter, gradient, tooltip, animation) {
  const option = Object.assign(base(animation), {
    grid: { left: 4, right: 64, top: 4, bottom: 4, containLabel: true },
    tooltip: Object.assign(tooltipBase(), { trigger: 'axis', axisPointer: { type: 'shadow' }, formatter: (p) => tooltip(rows[p[0].dataIndex]) }),
    xAxis: { type: 'value', show: false },
    yAxis: categoryAxis(labels, { axisLine: { show: false }, axisLabel: { color: INK, fontSize: 12 } }),
    series: [{
      type: 'bar', data: values, barMaxWidth: 14, showBackground: true,
      backgroundStyle: { color: '#F2F5F4', borderRadius: [0, 7, 7, 0] },
      itemStyle: { color: gradient, borderRadius: [0, 7, 7, 0] },
      label: { show: true, position: 'right', color: MUTED, fontFamily: NUM_FONT, formatter: (p) => formatter(p.value) },
    }],
  });
  return withEmpty(option, !rows.length);
}

function products(d, animation) {
  const rows = (d.top_products || []).slice().reverse();
  return ranking(rows, rows.map((x) => truncate(x.name, 10)), rows.map((x) => x.quantity), (v) => v + ' 件',
    horizontal('#7FC9C0', '#0E8C8C'), (x) => tooltipText(x.name) + '<br/>销量 ' + x.quantity + ' 件<br/>销售额 ' + money(x.revenue_cents), animation);
}

function sellers(d, animation) {
  const rows = (d.top_sellers || []).slice().reverse();
  return ranking(rows, rows.map((x) => truncate(x.name, 8)), rows.map((x) => yuan(x.sales_cents)), (v) => '¥' + compact(v),
    horizontal('#9DB8EE', '#155BD4'),
    (x) => tooltipText(x.name) + (x.tier_name ? '（' + tooltipText(x.tier_name) + '）' : '') + '<br/>实付业绩 ' + money(x.sales_cents) + '<br/>订单 ' + x.order_count + ' 笔，客户 ' + x.buyer_count + ' 人', animation);
}

function cities(d, animation) {
  const rows = d.city_sales || [];
  const option = Object.assign(base(animation), {
    legend: { top: 0, right: 0, icon: 'roundRect', itemWidth: 12, itemHeight: 4, textStyle: { color: MUTED } },
    grid: { left: 8, right: 8, top: 40, bottom: 8, containLabel: true },
    tooltip: axisTooltip({ '实付金额': yuanText, '订单数': countText('笔') }),
    xAxis: categoryAxis(rows.map((x) => x.name)),
    yAxis: [valueAxis('金额（元）'), valueAxis('订单', { minInterval: 1, splitLine: { show: false } })],
    series: [
      { name: '实付金额', type: 'bar', barMaxWidth: 26, data: rows.map((x) => yuan(x.paid_cents)), itemStyle: { borderRadius: [4, 4, 0, 0], color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: '#155BD4' }, { offset: 1, color: '#7FA6EA' }] } } },
      line('订单数', rows.map((x) => x.order_count), '#D99A00', { yAxisIndex: 1, showSymbol: true }),
    ],
  });
  return withEmpty(option, !rows.length);
}

function hourly(d, animation) {
  const rows = d.hourly || [];
  const values = rows.map((x) => x.order_count);
  const max = Math.max(1, ...values);
  const option = Object.assign(base(animation), {
    tooltip: Object.assign(tooltipBase(), { trigger: 'item', formatter: (p) => tooltipText(p.name) + '<br/>下单 ' + p.value + ' 笔，付款 ' + (rows[p.dataIndex] ? rows[p.dataIndex].paid_orders : 0) + ' 笔' }),
    polar: { radius: ['14%', '76%'], center: ['50%', '52%'] },
    angleAxis: { type: 'category', data: rows.map((x) => x.hour + '时'), startAngle: 90, axisTick: { show: false },
      axisLine: { lineStyle: { color: LINE } }, axisLabel: { color: MUTED, interval: 2, fontSize: 11 }, splitLine: { show: true, lineStyle: { color: LINE } } },
    radiusAxis: { minInterval: 1, axisLabel: { show: false }, axisLine: { show: false }, axisTick: { show: false }, splitLine: { lineStyle: { color: LINE, type: 'dashed' } } },
    visualMap: { show: false, min: 0, max, inRange: { color: ['#CFE0F7', '#155BD4'] } },
    series: [{ type: 'bar', coordinateSystem: 'polar', roundCap: true, barWidth: '70%', data: values }],
  });
  return withEmpty(option, !values.some(Boolean));
}

function growth(d, animation) {
  const rows = d.trend || [];
  const option = Object.assign(base(animation), {
    legend: { top: 0, left: 0, icon: 'roundRect', itemWidth: 12, itemHeight: 4, textStyle: { color: MUTED } },
    grid: { left: 8, right: 8, top: 40, bottom: 8, containLabel: true },
    tooltip: axisTooltip({ '新增用户': countText('人'), '订水桶数': countText('桶'), '水票核销': countText('桶') }),
    xAxis: categoryAxis(rows.map((x) => x.day.slice(5))),
    yAxis: valueAxis('数量', { minInterval: 1 }),
    series: [
      { name: '订水桶数', type: 'bar', barMaxWidth: 10, data: rows.map((x) => x.water_buckets), itemStyle: { color: 'rgba(43,163,201,.55)', borderRadius: [3, 3, 0, 0] } },
      line('水票核销', rows.map((x) => x.ticket_redeemed), '#0E8C8C', { lineStyle: { width: 2, color: '#0E8C8C' } }),
      line('新增用户', rows.map((x) => x.new_users), '#7A5CC8', { areaStyle: { color: vertical('#7A5CC8') } }),
    ],
  });
  return withEmpty(option, !rows.some((x) => x.new_users || x.water_buckets || x.ticket_redeemed));
}

export const BUILDERS = { trend, status, kind, allocation, products, sellers, cities, hourly, growth };

export function buildOptions(data, animation) {
  const out = {};
  for (const key of CHART_KEYS) out[key] = BUILDERS[key](data || {}, animation !== false);
  return out;
}

/* ------------------------------------------------------------------ KPI band */

function delta(current, previous) {
  if (!previous) return null;
  return (current - previous) / previous;
}

export function kpis(data) {
  const s = (data && data.summary) || {};
  const p = (data && data.previous) || {};
  const item = (key, label, value, text, lowerIsBetter) => ({ key, label, value, text, delta: delta(value, p[key] || 0), lowerIsBetter: !!lowerIsBetter });
  return [
    item('paid_cents', '实付金额', s.paid_cents || 0, money(s.paid_cents)),
    item('paid_orders', '支付订单', s.paid_orders || 0, String(s.paid_orders || 0) + ' 笔'),
    item('avg_order_cents', '客单价', s.avg_order_cents || 0, money(s.avg_order_cents)),
    item('buyer_count', '付款用户', s.buyer_count || 0, String(s.buyer_count || 0) + ' 人'),
    item('new_users', '新增用户', s.new_users || 0, String(s.new_users || 0) + ' 人'),
    item('refunded_cents', '退款金额', s.refunded_cents || 0, money(s.refunded_cents), true),
    item('ticket_redeemed', '水票核销', s.ticket_redeemed || 0, String(s.ticket_redeemed || 0) + ' 桶'),
    item('pay_rate', '支付转化', s.pay_rate || 0, ((s.pay_rate || 0) * 100).toFixed(1) + '%'),
  ];
}

export function deltaText(value) {
  if (value == null || !isFinite(value)) return '上期无数据';
  const pct = Math.abs(value * 100);
  return (value > 0 ? '较上期 +' : value < 0 ? '较上期 −' : '与上期持平 ') + (value === 0 ? '' : (pct >= 100 ? pct.toFixed(0) : pct.toFixed(1)) + '%');
}

/* ------------------------------------------------------------------ mounting */

/**
 * Initialise every chart whose element is present and keep it in sync.
 * @param echarts  the echarts namespace (window.echarts or the npm import)
 * @param elements map of chart key -> HTMLElement
 * @param data     /admin/dashboard payload
 * @param options  { animation?: boolean }
 */
export function mountCharts(echarts, elements, data, options) {
  const animation = !(options && options.animation === false);
  const charts = {};
  for (const key of CHART_KEYS) {
    const el = elements[key];
    if (el) charts[key] = echarts.getInstanceByDom(el) || echarts.init(el, null, { renderer: 'canvas' });
  }
  function update(next) {
    const built = buildOptions(next, animation);
    for (const key of Object.keys(charts)) charts[key].setOption(built[key], true);
  }
  function resize() { for (const key of Object.keys(charts)) charts[key].resize(); }
  let observer = null;
  if (typeof ResizeObserver === 'function') {
    observer = new ResizeObserver(() => resize());
    for (const key of Object.keys(charts)) observer.observe(elements[key]);
  } else if (typeof window !== 'undefined') {
    window.addEventListener('resize', resize);
  }
  update(data);
  return {
    charts, update, resize,
    dispose() {
      if (observer) observer.disconnect(); else if (typeof window !== 'undefined') window.removeEventListener('resize', resize);
      for (const key of Object.keys(charts)) charts[key].dispose();
    },
  };
}
