import { locations, products } from './catalog.js';

const catalogWater = products.find((product) => product.kind === 'water' && !product.demo);
const primaryCity = locations.cities.find((city) => city.id === catalogWater.cityId);
export const waterCities = [
  primaryCity,
  ...locations.cities.filter((city) => city.id !== primaryCity.id),
];
export const waterCommunities = locations.communities;
export const waterStores = locations.stores.map((outlet) => ({ ...outlet, service: '社区配送' }));

export const waterProducts = [
  {
    id: catalogWater.id,
    name: catalogWater.name.replace(/\s*18\.9\s*L$/i, ''),
    volume: '18.9 L',
    priceCents: catalogWater.price,
    stock: catalogWater.stock,
    sharedStock: true,
    use: '桶装送水 · 社区门店配送',
  },
  {
    id: 'water-125',
    name: '澧沄桶装水（模拟）',
    volume: '12.5 L',
    priceCents: 2200,
    stock: 4800,
    use: '日常饮用 · 家庭与小型办公室',
  },
  {
    id: 'water-150',
    name: '澧沄桶装水（模拟）',
    volume: '15 L',
    priceCents: 2900,
    stock: 5400,
    use: '共享饮水 · 办公和会议',
  },
];

export const waterOffers = [
  {
    id: 'card-125-60',
    category: 'card',
    productId: 'water-125',
    name: '12.5 L 水卡 · 60 桶',
    paid: 52,
    bonus: 8,
    priceCents: products.find((item) => item.id === 'card-125-60').price,
    stock: products.find((item) => item.id === 'card-125-60').stock,
  },
  {
    id: 'card-125-100',
    category: 'card',
    productId: 'water-125',
    name: '12.5 L 水卡 · 100 桶',
    paid: 86,
    bonus: 14,
    priceCents: products.find((item) => item.id === 'card-125-100').price,
    stock: products.find((item) => item.id === 'card-125-100').stock,
  },
  {
    id: 'card-150-60',
    category: 'card',
    productId: 'water-150',
    name: '15 L 水卡 · 60 桶',
    paid: 50,
    bonus: 10,
    priceCents: products.find((item) => item.id === 'card-150-60').price,
    stock: products.find((item) => item.id === 'card-150-60').stock,
  },
  {
    id: 'card-150-120',
    category: 'card',
    productId: 'water-150',
    name: '15 L 水卡 · 120 桶',
    paid: 100,
    bonus: 20,
    priceCents: products.find((item) => item.id === 'card-150-120').price,
    stock: products.find((item) => item.id === 'card-150-120').stock,
  },
  {
    id: 'ticket-125',
    category: 'ticket',
    productId: 'water-125',
    name: '12.5 L 电子水票',
    paid: 1,
    bonus: 0,
    priceCents: 2200,
  },
  {
    id: 'ticket-150',
    category: 'ticket',
    productId: 'water-150',
    name: '15 L 电子水票',
    paid: 1,
    bonus: 0,
    priceCents: 2900,
  },
  {
    id: 'ticket-189',
    category: 'ticket',
    productId: catalogWater.id,
    name: '18.9 L 电子水票',
    paid: 1,
    bonus: 0,
    priceCents: catalogWater.price,
  },
  {
    id: 'group-1',
    category: 'group',
    productId: 'water-125',
    name: '社区拼团水票套餐',
    paid: 0,
    bonus: 0,
    priceCents: null,
  },
];

const storeActorIds = ['store-yong', 'store-wuling', 'store-central'];
const otherCity = waterCities.find((city) => city.id !== primaryCity.id);
export const waterActors = [
  { id: 'ticket-admin', role: 'admin', name: '平台票务员' },
  ...waterStores.map((outlet, index) => ({
    id: storeActorIds[index] || 'store-' + outlet.id,
    role: 'store',
    name: outlet.name + ' · 门店',
    storeId: outlet.id,
    cityId: outlet.cityId,
  })),
  {
    id: 'rider-yong',
    role: 'rider',
    name: primaryCity.name + '配送员小周',
    cityId: primaryCity.id,
  },
  {
    id: 'rider-wuling',
    role: 'rider',
    name: primaryCity.name + '配送员小陈',
    cityId: primaryCity.id,
  },
  {
    id: 'rider-other-city',
    role: 'rider',
    name: otherCity.name + '配送员小刘',
    cityId: otherCity.id,
  },
];

export const waterOrderLabels = {
  pending_payment: '待模拟支付',
  paid: '待门店交接',
  shipped: '待骑手接单',
  delivering: '配送中',
  delivered: '待确认收货',
  completed: '已完成',
  cancelled: '已取消',
  refund_pending: '退款待审核',
  refunded: '已退款',
};

export const waterMoney = (cents) => (Number(cents) / 100).toFixed(2).replace(/\.00$/, '');
export const waterDate = (timestamp) => {
  const date = new Date(timestamp);
  const fields = [date.getMonth() + 1, date.getDate(), date.getHours(), date.getMinutes()].map(
    (part) => String(part).padStart(2, '0'),
  );
  return date.getFullYear() + '-' + fields[0] + '-' + fields[1] + ' ' + fields[2] + ':' + fields[3];
};
