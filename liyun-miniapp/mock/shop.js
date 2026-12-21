import { supportsWallet } from '../utils/payment-wallets.js';

const CART = 'liyun:shop-cart';
const ORDERS = 'liyun:shop-orders';
const DRAFT = 'liyun:shop-draft';
const orderMessages = {
  paidCard: '模拟付款成功，电子水卡已发放',
  paid: '模拟付款成功',
  shipped: '包裹已发出（模拟）',
  refund: '已提交售后申请（模拟）',
};
const legacyOrderMessages = new Map([
  ['付款成功，电子水卡已发放（演示）', orderMessages.paidCard],
  ['付款成功（演示）', orderMessages.paid],
  ['包裹已发出（演示）', orderMessages.shipped],
  ['已提交售后申请（演示）', orderMessages.refund],
]);
export const REFERENCE_MEDIA = '/static/liyun/reference-shop/';
const REFERENCE_COVERS = new Set([
  'bottle-330', 'bottle-500', 'bottle-520', 'barrel-4', 'barrel-125', 'barrel-150',
  'card-125-60', 'card-125-100', 'card-150-60', 'card-150-120',
]);

const memory = new Map();
const storage = {
  get(key) {
    return typeof uni === 'undefined' ? memory.get(key) : uni.getStorageSync(key);
  },
  set(key, value) {
    if (typeof uni === 'undefined') memory.set(key, value);
    else uni.setStorageSync(key, value);
  },
};

const number = (value) => Number(value) || 0;
const timestamp = (value, index) => value == null ? index : Number(value) || Date.parse(value) || 0;
const matchText = (value) => String(value ?? '').normalize('NFKC').toLowerCase().trim();
const newId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 8);

export function priceText(value) {
  return (number(value) / 100).toFixed(2).replace(/\.00$/, '').replace(/(\.\d)0$/, '$1');
}

export function productImage(product) {
  return REFERENCE_COVERS.has(product.id) ? `${REFERENCE_MEDIA}${product.id}.jpg` : product.image;
}

export function productOptions(product) {
  const fallback = { id: 'default', name: '默认规格', price: number(product.price), stock: number(product.stock) };
  const specs = (Array.isArray(product.specs) ? product.specs : []).map((spec) => {
    if (typeof spec === 'string') return { ...fallback, id: spec, name: spec };
    const name = spec?.name || spec?.label || spec?.value;
    const original = spec?.originalPrice ?? spec?.marketPrice;
    return name ? {
      id: String(spec.id ?? name),
      name,
      price: number(spec.price ?? fallback.price),
      stock: number(spec.stock ?? fallback.stock),
      original: original == null ? undefined : number(original),
    } : null;
  }).filter(Boolean);
  return specs.length ? specs : [fallback];
}

export function productSpecs(product) {
  return productOptions(product).map((spec) => spec.name);
}

export function productType(product) {
  if (product.kind === 'water_card') return 'water_card';
  if (product.filterType === 'virtual' || product.filterType === 'paid_coupon' || product.filterType === 'electronic') {
    return 'digital';
  }
  if (product.type) return product.type;
  const text = String(product.category) + product.name;
  return /水票|水卡|兑换券/.test(text) ? 'digital' : 'physical';
}

export function productVolume(product) {
  const configured = Number(product.volumeMl);
  if (Number.isInteger(configured) && configured > 0) return configured;
  const match = matchText(product.name).match(/(?:^|[^\d.])(\d+(?:\.\d+)?)\s*(毫升|公升|升|ml|l)(?![a-z])/);
  if (!match) return 0;
  const multiplier = match[2] === 'ml' || match[2] === '毫升' ? 1 : 1000;
  return Math.round(Number(match[1]) * multiplier);
}

export function volumeLabel(milliliters) {
  if (!milliliters) return '';
  return milliliters >= 1000 ? `${milliliters / 1000} L` : `${milliliters} mL`;
}

export function catalogGroups(products) {
  const categories = new Map();
  for (const product of products) {
    if (!product.category) continue;
    const key = String(product.category);
    if (!categories.has(key)) categories.set(key, new Set());
    const volume = productVolume(product);
    if (volume) categories.get(key).add(volume);
  }
  return [...categories.entries()].map(([key, volumes]) => ({
    key,
    label: key,
    volumes: [...volumes].sort((left, right) => left - right)
      .map((value) => ({ key: value, label: volumeLabel(value) })),
  }));
}

export function filterProducts(products, filters = {}) {
  const words = matchText(filters.query).split(/\s+/).filter(Boolean);
  const minimum = filters.minimum ?? 0;
  const maximum = filters.maximum ?? Infinity;
  const result = products.filter((item) => {
    const volume = productVolume(item);
    const info = matchText([item.name, item.category, item.description, volumeLabel(volume).replace(' ', ''), ...productSpecs(item)].join(' '));
    const matchesCategory = !filters.category || filters.category === 'all' ||
      String(item.category) === String(filters.category);
    const type = productType(item);
    const listingType = item.filterType || (type === 'water_card' ? 'electronic' : type === 'digital' ? 'virtual' : type);
    const matchesType = !filters.type || listingType === filters.type ||
      (filters.type === 'digital' && type !== 'physical');
    return matchesCategory && matchesType && (!filters.volumeMl || volume === Number(filters.volumeMl)) &&
      item.price >= minimum && item.price <= maximum &&
      words.every((word) => info.includes(word));
  });
  const sorters = {
    sales: (left, right) => number(right.sales ?? right.sold) - number(left.sales ?? left.sold),
    newest: (left, right) => timestamp(right.createdAt ?? right.created_at, products.indexOf(right)) -
      timestamp(left.createdAt ?? left.created_at, products.indexOf(left)),
    'price-asc': (left, right) => left.price - right.price,
    'price-desc': (left, right) => right.price - left.price,
  };
  return sorters[filters.order] ? result.sort(sorters[filters.order]) : result;
}

function lineFor(product, spec, quantity) {
  const specs = productOptions(product);
  const chosen = spec ? specs.find((option) => option.id === spec || option.name === spec) : specs[0];
  if (!chosen) throw new Error('请选择有效的规格');
  if (!Number.isInteger(quantity) || quantity < 1 || quantity > Math.min(chosen.stock, number(product.stock))) {
    throw new Error('库存不足，请调整购买数量');
  }
  return {
    key: JSON.stringify([String(product.id), chosen.id]),
    id: String(product.id),
    name: product.name,
    spec: chosen.name,
    price: chosen.price,
    original: Math.max(chosen.price, chosen.original ?? number(product.originalPrice ?? product.marketPrice)),
    stock: number(product.stock),
    skuStock: chosen.stock,
    image: productImage(product),
    type: productType(product),
    quantity,
    selected: true,
  };
}

function sum(lines) {
  const count = lines.reduce((amount, line) => amount + line.quantity, 0);
  const amount = lines.reduce((total, line) => total + line.price * line.quantity, 0);
  const original = lines.reduce((total, line) => total + Math.max(line.price, line.original || 0) * line.quantity, 0);
  return { count, amount, original, discount: original - amount };
}

export function cartLinePricing(line) {
  const original = Math.max(line.price, line.original || 0);
  const price = line.selected ? line.price : original;
  return { price, original, discount: original - price };
}

function verifyStock(lines, line, quantity) {
  const otherQuantity = lines.filter((item) => item.id === line.id && item.key !== line.key)
    .reduce((total, item) => total + item.quantity, 0);
  if (!Number.isInteger(quantity) || quantity < 1 || quantity > (line.skuStock ?? line.stock) || quantity + otherQuantity > line.stock) {
    throw new Error('库存不足，请调整购买数量');
  }
}

function validatePayment(method) {
  if (!supportsWallet(method)) throw new Error('请选择当前可用的支付方式');
}

export const orderStatuses = {
  unpaid: '待支付',
  processing: '待发货／待消费',
  shipped: '待收货',
  review: '待评价',
  complete: '已完成',
  cancelled: '已取消',
};

function paidStatus(order) {
  return order.lines.every((line) => line.type === 'water_card') ? 'complete' : 'processing';
}

function displayOrder(order) {
  if (!order?.history) return order;
  const history = order.history.map((entry) => {
    const message = legacyOrderMessages.get(entry.message);
    return message ? { ...entry, message } : entry;
  });
  return { ...order, history };
}

export function createShop(persistence = storage, issueWaterCards = () => {}) {
  const cart = () => persistence.get(CART) || [];
  const orders = () => persistence.get(ORDERS) || [];
  const selected = () => cart().filter((line) => line.selected);
  const saveCart = (lines) => persistence.set(CART, lines);

  function updateOrder(id, action, data = {}) {
    const list = orders();
    const index = list.findIndex((item) => item.id === id);
    if (index < 0) throw new Error('订单不存在');
    const order = { ...list[index] };
    const now = Date.now();
    let message = '';
    if (action === 'pay' && order.status === 'unpaid') {
      validatePayment(data.payment);
      order.status = paidStatus(order);
      order.payment = data.payment;
      issueWaterCards(order);
      message = order.lines.some((line) => line.type === 'water_card') ?
        orderMessages.paidCard : orderMessages.paid;
    } else if (action === 'cancel' && order.status === 'unpaid') {
      order.status = 'cancelled';
      message = '订单已取消';
    } else if (action === 'advance' && order.status === 'processing' && !order.refund) {
      order.status = 'shipped';
      message = orderMessages.shipped;
    } else if (action === 'receive' && order.status === 'shipped' && !order.refund) {
      order.status = 'review';
      message = '已确认收货';
    } else if (action === 'review' && order.status === 'review' && !order.refund) {
      const content = data.content?.trim();
      if (!content) throw new Error('请填写评价内容');
      order.review = { content, rating: data.rating || 5, at: now };
      order.status = 'complete';
      message = '商品评价已发布';
    } else if (action === 'refund' && order.payment && order.status !== 'cancelled') {
      if (order.refund) throw new Error('已有售后申请，请在售后列表查看');
      if (!data.reason?.trim()) throw new Error('请填写申请原因');
      order.refund = { status: 'requested', reason: data.reason.trim(), at: now };
      message = orderMessages.refund;
    } else {
      throw new Error('当前订单状态不能执行此操作');
    }
    order.history = [...order.history, { at: now, message }];
    list[index] = order;
    persistence.set(ORDERS, list);
    return displayOrder(order);
  }

  return {
    cart,
    orders: () => orders().map(displayOrder),
    draft: () => persistence.get(DRAFT),
    order: (id) => displayOrder(orders().find((item) => item.id === id)),
    totals: () => sum(selected()),
    add(product, spec, quantity = 1) {
      const line = lineFor(product, spec, quantity);
      const lines = cart();
      const index = lines.findIndex((item) => item.key === line.key);
      const nextQuantity = quantity + (lines[index]?.quantity || 0);
      verifyStock(lines, line, nextQuantity);
      line.quantity = nextQuantity;
      if (index < 0) lines.push(line);
      else lines[index] = line;
      saveCart(lines);
      return line.key;
    },
    setQuantity(key, quantity) {
      const lines = cart();
      const line = lines.find((item) => item.key === key);
      if (!line) return;
      verifyStock(lines, line, quantity);
      line.quantity = quantity;
      saveCart(lines);
    },
    setSelected(key, value) {
      saveCart(cart().map((line) => line.key === key ? { ...line, selected: value } : line));
    },
    selectAll(value) {
      saveCart(cart().map((line) => ({ ...line, selected: value })));
    },
    removeSelected() {
      saveCart(cart().filter((line) => !line.selected));
    },
    startCheckout(direct) {
      const lines = direct
        ? [lineFor(direct.product, direct.spec, direct.quantity)]
        : selected();
      if (!lines.length) throw new Error('请选择结算商品');
      const draft = { id: newId(), lines, fromCart: !direct, ...sum(lines) };
      persistence.set(DRAFT, draft);
      return draft;
    },
    submit(id, { address, payment, store, waterCustomerId = '', note = '' } = {}) {
      const list = orders();
      const previous = list.find((order) => order.draftId === id);
      if (previous) return displayOrder(previous);
      const draft = persistence.get(DRAFT);
      if (!draft || draft.id !== id) throw new Error('结算已过期，请重新选择商品');
      if (draft.lines.some((line) => line.type === 'physical') && !address?.detail) {
        throw new Error('请选择收货地址');
      }
      const hasCards = draft.lines.some((line) => line.type === 'water_card');
      if (hasCards && !store?.id) throw new Error('请选择水卡核销门店');
      if (payment) validatePayment(payment);
      const at = Date.now();
      const order = {
        ...draft, id, draftId: id, at, note, address: address || null, payment: payment || '',
        storeId: store?.id || '', storeName: store?.name || '', waterCustomerId,
        status: payment ? paidStatus(draft) : 'unpaid',
        history: [
          { at, message: '订单已创建' },
          ...(payment ? [{ at, message: hasCards ? orderMessages.paidCard : orderMessages.paid }] : []),
        ],
      };
      if (payment) issueWaterCards(order);
      persistence.set(ORDERS, [order, ...list]);
      if (draft.fromCart) {
        saveCart(cart().flatMap((line) => {
          const purchased = draft.lines.find((item) => item.key === line.key);
          const quantity = line.quantity - (purchased?.quantity || 0);
          return quantity > 0 ? [{ ...line, quantity }] : [];
        }));
      }
      return order;
    },
    transition: updateOrder,
  };
}

export const shop = createShop();
