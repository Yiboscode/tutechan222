import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import test from 'node:test';
import { products, locations, banners, waterSource } from '../mock/catalog.js';

test('catalog keeps published spring water price and supplies local images for every item', () => {
  const water = products.find((item) => item.name === '澧沄天然山泉水 18.9L');
  assert.equal(water.price, 2000);
  assert.equal(water.stock, 199);
  assert.equal(water.specs[0].price, 2000);
  assert.equal(water.demo, false);
  assert.equal(products.some((item) => item.demo && item.name.includes('15L')), true);
  for (const item of products) {
    assert.ok(existsSync(new URL('..' + item.image, import.meta.url)), item.id);
  }
});

test('every delivery store points at a community in the same city', () => {
  for (const store of locations.stores) {
    const community = locations.communities.find((item) => item.id === store.communityId);
    assert.equal(community.cityId, store.cityId);
    assert.ok(locations.cities.some((city) => city.id === store.cityId));
  }
  assert.ok(locations.cities.some((city) => city.name === '张家界'));
});

test('all homepage and water source media load from the package', () => {
  for (const path of [...banners.map((banner) => banner.image), waterSource.poster, waterSource.video]) {
    assert.match(path, /^\/static\//);
    assert.ok(existsSync(new URL('..' + path, import.meta.url)), path);
  }
});

test('water catalog exposes the reference volume groups without replacing the original spring water', () => {
  for (const millilitres of [330, 500, 520, 4000, 12500, 15000, 18900]) {
    assert.ok(products.some((item) => item.volumeMl === millilitres), String(millilitres));
  }
  const fourLitre = products.find((item) => item.volumeMl === 4000);
  assert.equal(fourLitre.filterType, 'physical');
  assert.ok(fourLitre.specs.length >= 2);
  assert.ok(fourLitre.images.every((path) => existsSync(new URL('..' + path, import.meta.url))));
  assert.ok(products.filter((item) => item.kind === 'water_card').every((item) => item.filterType === 'electronic'));
});

test('mobile tabs reach all five main sections while cart stays a standalone page', () => {
  const config = JSON.parse(readFileSync(new URL('../pages.json', import.meta.url), 'utf8'));
  const order = ['liyun-shop/home', 'liyun-shop/water-shop', 'liyun-shop/market', 'liyun-account/membership', 'liyun-account/profile'].map((path) => 'pages/' + path);
  assert.equal(config.tabBar.position, 'bottom');
  assert.deepEqual(config.tabBar.list.map((entry) => entry.text), ['首页', '订水商城', '臻品商城', '会员中心', '我的']);
  assert.deepEqual(config.tabBar.list.map((entry) => entry.pagePath), order);
  assert.match(config.tabBar.list[2].iconPath, /discover-mascot\.png$/);
  for (const path of [...order, 'pages/liyun-shop/catalog', 'pages/liyun-shop/source']) {
    assert.ok(config.pages.some((entry) => entry.path === path), path);
    assert.ok(existsSync(new URL('../' + path + '.vue', import.meta.url)), path);
  }
  assert.ok(config.subPackages.some((group) => group.root === 'pages/liyun-shop/flow' && group.pages.some((entry) => entry.path === 'cart')));
  for (const entry of config.tabBar.list) {
    assert.ok(existsSync(new URL('../' + entry.iconPath, import.meta.url)), entry.text);
    assert.ok(existsSync(new URL('../' + entry.selectedIconPath, import.meta.url)), entry.text);
  }
});
