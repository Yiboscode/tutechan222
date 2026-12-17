import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { BUILDERS } from '../src/admin/dashboard/dashboardCharts.js';

test('rankings show product and salesperson display text as plain text', () => {
  const name = '样例 <限量> & "测试"';
  const escaped = '样例 &lt;限量&gt; &amp; &quot;测试&quot;';
  const activeBar = [{ dataIndex: 0 }];
  const products = BUILDERS.products({ top_products: [{ name, quantity: 2, revenue_cents: 50 }] }, false);
  const sellers = BUILDERS.sellers({ top_sellers: [{ name, tier_name: '第 <1> 级', sales_cents: 50 }] }, false);
  assert.ok(products.tooltip.formatter(activeBar).startsWith(`${escaped}<br/>`));
  assert.ok(sellers.tooltip.formatter(activeBar).startsWith(`${escaped}（第 &lt;1&gt; 级）<br/>`));
});

test('both dashboards ship the same tooltip formatter', async () => {
  const [embedded, standalone] = await Promise.all([
    readFile(new URL('../src/admin/dashboard/dashboardCharts.js', import.meta.url)),
    readFile(new URL('../../server/static/dashboard/charts.js', import.meta.url)),
  ]);
  assert.deepEqual(embedded, standalone);
});
