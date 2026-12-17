import { CHART_LAYOUT, kpis, deltaText, mountCharts } from './charts.js';

const REDUCED_MOTION = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const $ = (selector) => document.querySelector(selector);
const form = $('#filters');
let controller = null;

async function api(path) {
  const response = await fetch('/mall-api' + path, { credentials: 'same-origin', headers: { Accept: 'application/json' } });
  let body = {};
  try { body = await response.json(); } catch (e) { /* non-JSON error page */ }
  if (!response.ok) {
    const error = new Error((body.error && body.error.message) || '请求未完成（' + response.status + '）');
    error.status = response.status;
    throw error;
  }
  return body.data;
}

function notice(text, kind) {
  const box = $('#notice');
  box.hidden = !text;
  box.className = 'notice' + (kind === 'error' ? ' error' : '');
  box.textContent = text || '';
}

function iso(date) {
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 10);
}

function presetRange(button) {
  const today = new Date();
  if (button.dataset.month) return [iso(new Date(today.getFullYear(), today.getMonth(), 1)), iso(today)];
  const days = Number(button.dataset.days);
  return [iso(new Date(today.getTime() - (days - 1) * 86400000)), iso(today)];
}

function markPreset() {
  for (const button of form.querySelectorAll('.presets button')) {
    const [from, to] = presetRange(button);
    button.setAttribute('aria-pressed', String(form.from.value === from && form.to.value === to));
  }
}

function query() {
  const params = new URLSearchParams({ from: form.from.value, to: form.to.value });
  if (form.city_id.value) params.set('city_id', form.city_id.value);
  return params;
}

function buildPanels() {
  const grid = $('#grid');
  grid.textContent = '';
  const elements = {};
  for (const item of CHART_LAYOUT) {
    const panel = document.createElement('article');
    panel.className = 'panel' + (item.wide ? ' wide' : '') + (item.tall ? ' tall' : '');
    const title = document.createElement('h2');
    title.textContent = item.title;
    const hint = document.createElement('p');
    hint.className = 'hint';
    hint.textContent = item.hint;
    const chart = document.createElement('div');
    chart.className = 'chart';
    chart.setAttribute('role', 'img');
    chart.setAttribute('aria-label', item.title);
    panel.append(title, hint, chart);
    grid.appendChild(panel);
    elements[item.key] = chart;
  }
  return elements;
}

function renderKpis(data) {
  const box = $('#kpis');
  box.textContent = '';
  for (const item of kpis(data)) {
    const cell = document.createElement('div');
    cell.className = 'kpi';
    const better = item.delta == null || item.delta === 0 ? '' : (item.delta > 0) !== item.lowerIsBetter ? ' up' : ' down';
    const label = document.createElement('div');
    label.className = 'kpi-label';
    label.textContent = item.label;
    const value = document.createElement('div');
    value.className = 'kpi-value';
    value.textContent = item.text;
    value.title = item.text;
    const delta = document.createElement('div');
    delta.className = 'kpi-delta' + better;
    delta.textContent = deltaText(item.delta);
    cell.append(label, value, delta);
    box.appendChild(cell);
  }
}

function renderTodo(todo) {
  const box = $('#todo');
  const items = [
    ['待审核商品', todo.pending_products],
    ['待审批售后', todo.pending_refunds],
    ['待审批提现', todo.pending_withdrawals],
    ['待审核执照', todo.pending_licenses],
  ].filter((x) => x[1] > 0);
  box.hidden = !items.length;
  box.textContent = '';
  for (const [label, count] of items) {
    const link = document.createElement('span');
    link.textContent = label;
    const b = document.createElement('b');
    b.textContent = count;
    link.appendChild(b);
    box.appendChild(link);
  }
}

async function refresh(echarts, elements) {
  const grid = $('#grid');
  grid.setAttribute('aria-busy', 'true');
  const params = query();
  history.replaceState(null, '', location.pathname + '?' + params.toString());
  $('#export').href = '/mall-api/admin/export/reports.csv?' + params.toString();
  try {
    const data = await api('/admin/dashboard?' + params.toString());
    const city = form.city_id.selectedOptions[0];
    $('#period').textContent = data.from + ' 至 ' + data.to + (data.city_id ? '，' + city.textContent : '，全部城市') + '；与上一等长区间对比';
    notice('');
    renderKpis(data);
    renderTodo(data.todo || {});
    if (controller) controller.update(data);
    else controller = mountCharts(echarts, elements, data, { animation: !REDUCED_MOTION });
  } catch (error) {
    notice(error.message, 'error');
  } finally {
    grid.setAttribute('aria-busy', 'false');
    markPreset();
  }
}

async function start() {
  const params = new URLSearchParams(location.search);
  const thirty = form.querySelector('[data-days="30"]');
  const [from, to] = presetRange(thirty);
  form.from.value = params.get('from') || from;
  form.to.value = params.get('to') || to;
  let me;
  try {
    me = await api('/auth/me');
  } catch (error) {
    if (error.status === 401) {
      notice('请先登录管理后台，再刷新本页。', 'error');
      const login = document.createElement('a');
      login.href = '/mall/#/login';
      login.textContent = '前往登录';
      $('#notice').appendChild(login);
    } else {
      notice(error.message, 'error');
    }
    $('#period').textContent = '';
    return;
  }
  if (!me.user || me.user.role !== 'admin') {
    notice('经营总览仅向平台管理员开放。', 'error');
    $('#period').textContent = '';
    return;
  }
  try {
    const boot = await api('/bootstrap');
    for (const city of boot.cities || []) {
      const option = document.createElement('option');
      option.value = city.id;
      option.textContent = city.name;
      form.city_id.appendChild(option);
    }
    form.city_id.value = params.get('city_id') || '';
  } catch (error) { /* the city filter is optional */ }
  const elements = buildPanels();
  const echarts = window.echarts;
  if (!echarts) {
    notice('图表组件未能加载，请检查本地部署文件。', 'error');
    return;
  }
  form.addEventListener('submit', (event) => { event.preventDefault(); refresh(echarts, elements); });
  form.city_id.addEventListener('change', () => refresh(echarts, elements));
  for (const button of form.querySelectorAll('.presets button')) {
    button.addEventListener('click', () => {
      const [a, b] = presetRange(button);
      form.from.value = a;
      form.to.value = b;
      refresh(echarts, elements);
    });
  }
  await refresh(echarts, elements);
}

start();
