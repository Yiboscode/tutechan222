import {
  waterActors,
  waterCities,
  waterCommunities,
  waterOffers,
  waterProducts,
  waterStores,
} from './waterFixtures.js';
import { WATER_CARD_VALID_DAYS } from './waterCardContent.js';
import { supportsWallet } from '../utils/payment-wallets.js';

export * from './waterFixtures.js';

const storageKey = 'liyun.water.v1';
const day = 24 * 60 * 60 * 1000;
const paymentWindow = 30 * 60 * 1000;
const priorShopCardPrices = {
  'card-125-60': 69900,
  'card-125-100': 109900,
  'card-150-60': 79900,
  'card-150-120': 149900,
};
const unique = () =>
  Date.now().toString(36).toUpperCase() + Math.random().toString(36).slice(2, 7).toUpperCase();
const copy = (value) => JSON.parse(JSON.stringify(value));
const clean = (value) => String(value ?? '').trim();
const find = (rows, id) => rows.find((row) => row.id === id);

function requireThat(condition, message) {
  if (!condition) throw new Error(message);
}

function amount(value, maximum = 999) {
  const count = Number(value);
  requireThat(
    Number.isInteger(count) && count > 0 && count <= maximum,
    '请填写 1 至 ' + maximum + ' 的正整数数量',
  );
  return count;
}

function lookupStore(storeId) {
  const outlet = find(waterStores, storeId);
  requireThat(outlet, '请选择已开通服务的社区门店');
  return outlet;
}

function lookupProduct(productId) {
  const product = find(waterProducts, productId);
  requireThat(product, '请选择在售商品');
  return product;
}

function displayWaterTitle(item) {
  if (item.productId !== 'water-125' && item.productId !== 'water-150') return item;
  if (item.title === '澧沄桶装水（演示）')
    return { ...item, title: lookupProduct(item.productId).name };
  if (item.title === '澧沄桶装水（演示） · 发放水票')
    return { ...item, title: lookupProduct(item.productId).name + ' · 发放水票' };
  return item;
}

function orderLocation(value) {
  if (!value) return null;
  const { latitude, longitude } = value;
  requireThat(
    Number.isFinite(latitude) &&
      Number.isFinite(longitude) &&
      Math.abs(latitude) <= 90 &&
      Math.abs(longitude) <= 180,
    '地址点位无效，请重新选点',
  );
  return { latitude, longitude };
}

function staff(actor) {
  const account = find(waterActors, actor?.id);
  requireThat(account, '请选择已开通的工作人员身份');
  return account;
}

function admin(actor) {
  const account = staff(actor);
  requireThat(account.role === 'admin', '仅平台票务员可操作');
  return account;
}

function inScope(account, storeId) {
  if (account.role === 'store') return account.storeId === storeId;
  return account.cityId === lookupStore(storeId).cityId;
}

function scopeMessage(account) {
  return account.role === 'store'
    ? '仅可处理本门店范围的票务或订单'
    : '仅可处理同城门店的票务或订单';
}

function stockKey(storeId, productId) {
  return lookupProduct(productId).sharedStock ? productId : storeId + '|' + productId;
}

function initialState() {
  return {
    selection: {
      cityId: waterStores[0].cityId,
      communityId: waterStores[0].communityId,
      storeId: waterStores[0].id,
      address: '',
    },
    orders: [],
    tickets: [],
    paper: [],
    redemptions: [],
    codes: {},
    shopPayments: [],
    applications: [],
    stock: {},
    paperSequence: 0,
  };
}

function ticketIsOpen(ticket, now) {
  return (
    ticket.status === 'active' &&
    ticket.remaining > 0 &&
    (!ticket.expiresAt || ticket.expiresAt > now)
  );
}

function progress(state, customer) {
  const delivered = state.orders
    .filter(
      (item) => item.customer === customer && item.kind === 'water' && item.status === 'completed',
    )
    .reduce((sum, item) => sum + item.quantity, 0);
  const redeemed = state.redemptions
    .filter((item) => item.kind === 'electronic' && item.customer === customer)
    .reduce((sum, item) => sum + item.rewardQuantity, 0);
  const claimed = state.orders.filter(
    (item) => item.customer === customer && item.kind === 'gift' && item.status !== 'cancelled',
  ).length;
  const completed = delivered + redeemed;
  return {
    completed,
    claimed,
    every: 10,
    eligible: Math.max(0, Math.floor(completed / 10) - claimed),
  };
}

function redemptionCode(raw) {
  const value = clean(raw);
  const query = value.match(/(?:^|[?&])(?:h|t)=([A-Za-z0-9-]+)/i);
  return (query ? query[1] : value).toUpperCase();
}

export function createWaterStore(storage, clock = Date.now) {
  function read() {
    const value = storage.getStorageSync(storageKey);
    const state = value ? copy(value) : initialState();
    const expired = state.orders.filter(
      (order) => order.status === 'pending_payment' && order.createdAt + paymentWindow <= clock(),
    );
    for (const order of expired) {
      changeStock(state, order.storeId, order.productId, order.bucketCount);
      order.status = 'cancelled';
    }
    if (expired.length) storage.setStorageSync(storageKey, state);
    return state;
  }

  function transact(change) {
    const state = read();
    const output = change(state);
    storage.setStorageSync(storageKey, state);
    return output;
  }

  function stockOf(state, storeId, productId) {
    return state.stock[stockKey(storeId, productId)] ?? lookupProduct(productId).stock;
  }

  function changeStock(state, storeId, productId, delta) {
    const count = stockOf(state, storeId, productId) + delta;
    requireThat(count >= 0, '门店库存不足，请减少数量或选择其他门店');
    state.stock[stockKey(storeId, productId)] = count;
  }

  function offerAvailability(state, storeId, offer) {
    if (!storeId || !offer || offer.category === 'group') return 0;
    const bucketLimit = Math.floor(
      stockOf(state, storeId, offer.productId) / (offer.paid + offer.bonus),
    );
    if (offer.category !== 'card') return Math.min(200, bucketLimit);
    const sold = state.orders
      .filter(
        (item) =>
          item.storeId === storeId &&
          item.offerId === offer.id &&
          item.status !== 'cancelled' &&
          !(item.status === 'refunded' && item.refundedCents === item.totalCents),
      )
      .reduce((sum, item) => sum + item.quantity, 0);
    return Math.min(Math.max(0, offer.stock - sold), bucketLimit);
  }

  function ticketForOrder(state, order) {
    return state.tickets.find((item) => item.orderId === order.id);
  }

  function purchasedCard(state, ticket) {
    const order = ticket.orderId && find(state.orders, ticket.orderId);
    const offer = order && find(waterOffers, order.offerId);
    return offer?.category === 'card' ? offer : null;
  }

  function addTicket(
    state,
    { orderId = '', storeId, productId, customer, quantity, source, title, expiresAt = null },
  ) {
    const ticket = {
      id: 'E-' + unique(),
      orderId,
      storeId,
      productId,
      customer,
      source,
      title,
      quantity,
      remaining: quantity,
      status: 'active',
      createdAt: clock(),
      expiresAt,
    };
    state.tickets.unshift(ticket);
    return ticket;
  }

  function addOrder(state, input, isGift, quotedUnitPrice) {
    const customer = clean(input.customer);
    requireThat(customer, '请先登录再操作');
    const outlet = lookupStore(input.storeId);
    const offer = input.offerId ? find(waterOffers, input.offerId) : null;
    requireThat(!input.offerId || (offer && offer.category !== 'group'), '该套餐尚未开放购买');
    const product = lookupProduct(offer?.productId || input.productId);
    const kind = isGift ? 'gift' : offer ? 'ticket' : 'water';
    const quantity = isGift ? 1 : amount(input.quantity, offer?.stock || 200);
    const address = clean(input.address);
    const location = kind === 'ticket' ? null : orderLocation(input.location);
    requireThat(kind === 'ticket' || address.length >= 4, '请填写本小区的详细收货地址');
    const requestId = clean(input.requestId);
    const original =
      requestId &&
      state.orders.find((item) => item.customer === customer && item.requestId === requestId);
    if (original) {
      requireThat(
        original.storeId === outlet.id &&
          original.productId === product.id &&
          original.offerId === (offer?.id || '') &&
          original.kind === kind &&
          original.quantity === quantity &&
          original.address === address &&
          JSON.stringify(original.location || null) === JSON.stringify(location),
        '本次订单内容已变更，请重新提交',
      );
      return original;
    }
    if (isGift) requireThat(progress(state, customer).eligible > 0, '暂无可兑换的赠水');
    if (offer)
      requireThat(
        quantity <= offerAvailability(state, outlet.id, offer),
        '门店水票水卡库存不足，请减少数量或更换门店',
      );
    const bucketCount = offer ? (offer.paid + offer.bonus) * quantity : quantity;
    changeStock(state, outlet.id, product.id, -bucketCount);
    const order = {
      id: 'SW-' + unique(),
      requestId,
      kind,
      customer,
      productId: product.id,
      storeId: outlet.id,
      cityId: outlet.cityId,
      offerId: offer?.id || '',
      title: isGift ? '满 10 桶赠水' : offer?.name || product.name,
      quantity,
      bucketCount,
      address,
      location,
      totalCents: isGift
        ? 0
        : quantity * (quotedUnitPrice ?? offer?.priceCents ?? product.priceCents),
      status: isGift ? 'paid' : 'pending_payment',
      createdAt: clock(),
      riderId: '',
      followups: [],
    };
    state.orders.unshift(order);
    return order;
  }

  function orderTransition(state, id, action, actor, demoWallet) {
    const order = find(state.orders, id);
    requireThat(order, '未找到订单');
    if (['pay', 'cancel', 'receive'].includes(action)) {
      requireThat(actor === order.customer, '仅订单本人可操作');
      if (action === 'pay') {
        if (order.status === 'paid' || order.paidAt) return order;
        requireThat(order.status === 'pending_payment', '订单当前无法付款');
        if (demoWallet !== undefined) {
          requireThat(supportsWallet(demoWallet), '模拟支付方式无效');
          order.demoWallet = demoWallet;
        }
        order.status = 'paid';
        order.paidAt = clock();
        if (order.kind === 'ticket') {
          const expiresAt =
            find(waterOffers, order.offerId)?.category === 'card'
              ? clock() + WATER_CARD_VALID_DAYS * day
              : null;
          addTicket(state, {
            ...order,
            orderId: order.id,
            source: 'purchase',
            quantity: order.bucketCount,
            expiresAt,
          });
        }
      } else if (action === 'cancel') {
        requireThat(order.status === 'pending_payment', '已付款订单不能取消');
        changeStock(state, order.storeId, order.productId, order.bucketCount);
        order.status = 'cancelled';
      } else {
        requireThat(order.status === 'delivered', '仅送达订单可确认收货');
        order.status = 'completed';
      }
      return order;
    }

    const account = staff(actor);
    requireThat(order.kind !== 'ticket', '水票订单由票务核销完成');
    if (action === 'dispatch') {
      requireThat(
        account.role === 'store' && inScope(account, order.storeId),
        '仅本门店可交接订单',
      );
      requireThat(order.status === 'paid', '订单付款后才能交接或已交接');
      order.status = 'shipped';
    } else if (action === 'accept' || action === 'claim') {
      requireThat(
        account.role === 'rider' && inScope(account, order.storeId),
        '仅同城配送员可以接单',
      );
      if (order.riderId === account.id && order.status === 'delivering') return order;
      requireThat(order.status === 'shipped' && !order.riderId, '订单已接取或不在可接单状态');
      order.riderId = account.id;
      order.status = 'delivering';
      if (action === 'claim') {
        order.proof = { phase: 'accepted', version: (order.proof?.version || 0) + 1 };
      } else if (order.proof?.phase === 'released') {
        delete order.proof;
      }
    } else if (action === 'deliver') {
      requireThat(
        account.role === 'rider' && order.riderId === account.id,
        '仅接单骑手本人可确认送达',
      );
      requireThat(order.status === 'delivering', '订单须在配送中');
      requireThat(!order.proof || order.proof.phase === 'signed', '请到骑手配送中完成签到和签收');
      order.status = 'delivered';
    } else {
      throw new Error('不支持的订单操作');
    }
    return order;
  }

  function preview(state, raw, selectedActor) {
    const account = staff(selectedActor);
    requireThat(['store', 'rider'].includes(account.role), '仅门店或送水员可以核销');
    const code = redemptionCode(raw);
    const paper = state.paper.find((item) => item.code === code || item.serial === code);
    if (paper) {
      requireThat(inScope(account, paper.storeId), scopeMessage(account));
      requireThat(paper.status !== 'redeemed', '该纸票已核销，不可重复使用');
      requireThat(paper.status === 'issued', '该纸票已作废');
      return {
        kind: 'paper',
        code: paper.code,
        max: 1,
        paper,
        account,
        title: paper.serial + ' · ' + lookupProduct(paper.productId).name,
      };
    }
    const holder = Object.values(state.codes).find((item) => item.code === code);
    requireThat(holder, '水票核销码无效或已失效');
    requireThat(holder.expiresAt > clock(), '水票核销码已过期');
    const valid = state.tickets.filter(
      (ticket) => ticket.customer === holder.customer && ticketIsOpen(ticket, clock()),
    );
    const scoped = valid.filter((ticket) => inScope(account, ticket.storeId)).reverse();
    requireThat(scoped.length > 0, valid.length ? scopeMessage(account) : '该客户暂无可核销水票');
    const max = scoped.reduce((total, item) => total + item.remaining, 0);
    return {
      kind: 'electronic',
      code,
      max,
      scoped,
      account,
      customer: holder.customer,
      title: '电子水卡 / 水票',
    };
  }

  return {
    selection: () => read().selection,
    saveSelection(selection) {
      const city = find(waterCities, selection.cityId);
      const community = find(waterCommunities, selection.communityId);
      const outlet = find(waterStores, selection.storeId);
      requireThat(
        city && (!selection.communityId || community?.cityId === city.id),
        '小区不属于当前城市',
      );
      requireThat(
        !selection.storeId || (community && outlet?.communityId === community.id),
        '门店不属于当前城市或小区',
      );
      return transact((state) => {
        state.selection = {
          cityId: city.id,
          communityId: community?.id || '',
          storeId: outlet?.id || '',
          address: clean(selection.address),
          location: orderLocation(selection.location),
        };
        return state.selection;
      });
    },
    stock: (storeId, productId) => stockOf(read(), storeId, productId),
    offerStock: (storeId, offerId) =>
      offerAvailability(read(), storeId, find(waterOffers, offerId)),
    giftProgress: (customer) => progress(read(), customer),
    placeOrder: (input) => displayWaterTitle(transact((state) => addOrder(state, input, false))),
    claimGift: (input) => transact((state) => addOrder(state, input, true)),
    recordShopCardPayment({ orderId, customer, storeId, lines }) {
      const id = clean(orderId);
      const owner = clean(customer);
      requireThat(id && owner && Array.isArray(lines) && lines.length, '请选择有效的水卡订单');
      const content = lines
        .map((line) => {
          const offer = find(waterOffers, line.id);
          const priceCents = Number(line.price);
          requireThat(
            offer?.category === 'card' &&
              (priceCents === offer.priceCents || priceCents === priorShopCardPrices[offer.id]),
            '水卡规格或价格不一致',
          );
          return { offerId: offer.id, quantity: amount(line.quantity, offer.stock), priceCents };
        })
        .sort(
          (left, right) =>
            left.offerId.localeCompare(right.offerId) ||
            left.quantity - right.quantity ||
            left.priceCents - right.priceCents,
        );
      const fingerprintOf = (items) => JSON.stringify({ customer: owner, storeId, content: items });
      const fingerprint = fingerprintOf(content);
      return transact((state) => {
        const payments = state.shopPayments || (state.shopPayments = []);
        const previous = find(payments, id);
        if (previous) {
          const tickets = previous.ticketIds.map((ticketId) => find(state.tickets, ticketId));
          if (previous.fingerprint === fingerprint) return tickets;

          // Existing receipts did not include the price. Compare the issued orders before upgrading the receipt.
          const legacyFingerprint = fingerprintOf(
            content.map(({ offerId, quantity }) => ({ offerId, quantity })),
          );
          const samePrices =
            tickets.length === content.length &&
            tickets.every((ticket, index) => {
              const order = find(state.orders, ticket?.orderId);
              const line = content[index];
              return (
                order?.shopOrderId === id &&
                order.offerId === line.offerId &&
                order.quantity === line.quantity &&
                order.totalCents === line.quantity * line.priceCents
              );
            });
          requireThat(
            previous.fingerprint === legacyFingerprint && samePrices,
            '水卡支付记录与本次订单不一致',
          );
          previous.fingerprint = fingerprint;
          return tickets;
        }
        const tickets = content.map(({ offerId, quantity, priceCents }) => {
          const order = addOrder(
            state,
            { customer: owner, storeId, offerId, quantity },
            false,
            priceCents,
          );
          order.shopOrderId = id;
          orderTransition(state, order.id, 'pay', owner);
          return ticketForOrder(state, order);
        });
        payments.push({ id, fingerprint, ticketIds: tickets.map((ticket) => ticket.id) });
        return tickets;
      });
    },
    customerOrders: (customer) =>
      read().orders.filter((item) => item.customer === customer).map(displayWaterTitle),
    transition: (id, action, actor, demoWallet) =>
      displayWaterTitle(transact((state) => orderTransition(state, id, action, actor, demoWallet))),
    deliveryOrders(selectedActor) {
      const account = staff(selectedActor);
      requireThat(['store', 'rider'].includes(account.role), '仅门店或送水员可查看配送');
      const orders = read().orders
        .filter((order) => order.kind !== 'ticket' && inScope(account, order.storeId))
        .map(displayWaterTitle);
      if (account.role === 'store')
        return orders.filter((item) => !['pending_payment', 'cancelled'].includes(item.status));
      return orders
        .filter((item) => item.status === 'shipped' || item.riderId === account.id)
        .map(({ address, location, followups, proof, ...item }) =>
          item.riderId === account.id ? { ...item, address, location, proof } : item,
        );
    },
    deliveryStep(id, selectedActor, input) {
      const account = staff(selectedActor);
      return transact((state) => {
        const order = find(state.orders, id);
        const { action, version } = input;
        const station = account.role === 'store' && ['load', 'release', 'resume'].includes(action);
        requireThat(order && order.status === 'delivering', '任务状态已更新');
        requireThat(inScope(account, order.storeId) && (account.id === order.riderId || station), '无权办理此任务');
        const proof = order.proof || { phase: 'accepted', version: 0 };
        requireThat(version === proof.version, '配送进度已更新，请刷新任务');
        requireThat(!proof.exception_note || ['resume', 'release'].includes(action), '请先处理配送异常');
        const phases = { load: 'accepted', depart: 'loaded', checkin: 'departed', sign: 'checked' };
        if (phases[action]) requireThat(proof.phase === phases[action], '请按配送流程操作');
        if (action === 'load') {
          requireThat(input.units === order.quantity, '装车数量与订单不一致');
          proof.loaded_units = input.units;
          proof.phase = 'loaded';
        } else if (action === 'depart') {
          proof.departed_at = Math.floor(clock() / 1000);
          proof.phase = 'departed';
        } else if (action === 'checkin') {
          requireThat(orderLocation(input), '请先完成定位');
          proof.checked_at = Math.floor(clock() / 1000);
          proof.distance_m = null;
          if (order.location) {
            const rad = (degrees) => degrees * Math.PI / 180;
            const dlat = rad(input.latitude - order.location.latitude);
            const dlon = rad(input.longitude - order.location.longitude);
            const a = Math.sin(dlat / 2) ** 2 + Math.cos(rad(input.latitude)) *
              Math.cos(rad(order.location.latitude)) * Math.sin(dlon / 2) ** 2;
            const distance = 12742000 * Math.asin(Math.min(1, Math.sqrt(a)));
            requireThat(distance <= 500, '距离收货地点超过 500 米');
            proof.distance_m = Math.round(distance);
          }
          proof.phase = 'checked';
        } else if (action === 'sign') {
          requireThat(clean(input.receipt) && clean(input.receipt).length <= 120, '请填写签收人或回单编号');
          requireThat(Number.isInteger(input.returned_buckets) && input.returned_buckets >= 0 && input.returned_buckets <= 999, '回桶数量无效');
          proof.receipt = clean(input.receipt);
          proof.returned_buckets = input.returned_buckets;
          if (input.photo_id) proof.photo_id = input.photo_id;
          if (input.signature_id) proof.signature_id = input.signature_id;
          proof.phase = 'signed';
          proof.signed_at = clock();
        } else if (action === 'issue' || action === 'release') {
          requireThat(clean(input.note) && clean(input.note).length <= 300, '请说明具体原因');
          if (action === 'issue') proof.exception_note = clean(input.note);
          else {
            requireThat(proof.phase === 'accepted' || (station && proof.exception_note), '装车后请先上报异常');
            order.riderId = '';
            order.status = 'shipped';
            order.proof = { phase: 'released', version: version + 1 };
            order.followups.unshift({ note: clean(input.note), by: account.name, at: clock() });
            return order;
          }
        } else if (action === 'resume') {
          requireThat(proof.exception_note, '没有待处理的异常');
          proof.exception_note = '';
        } else throw new Error('不支持的配送操作');
        proof.version++;
        order.proof = proof;
        if (action === 'sign') orderTransition(state, id, 'deliver', account);
        return order;
      });
    },
    followup(id, selectedActor, note) {
      const account = staff(selectedActor);
      const detail = clean(note);
      requireThat(detail && detail.length <= 200, '请填写 1 至 200 字的跟进记录');
      const updated = transact((state) => {
        const order = find(state.orders, id);
        requireThat(
          order && account.role === 'store' && inScope(account, order.storeId),
          '仅本门店可记录订单跟进',
        );
        order.followups.unshift({ note: detail, by: account.name, at: clock() });
        return order;
      });
      return displayWaterTitle(updated);
    },
    customerTickets(customer) {
      const state = read();
      return state.tickets
        .filter((item) => item.customer === customer)
        .map((item) => {
          const expired = item.status === 'active' && item.expiresAt && item.expiresAt <= clock();
          const canReview =
            item.status === 'used' && !item.review && Boolean(purchasedCard(state, item));
          return { ...displayWaterTitle(item), status: expired ? 'expired' : item.status, canReview };
        });
    },
    reviewCard({ customer, ticketId, rating, content }) {
      const stars = Number(rating);
      const text = clean(content);
      requireThat(Number.isInteger(stars) && stars >= 1 && stars <= 5, '请选择 1 至 5 星');
      requireThat(text.length > 0 && text.length <= 200, '请输入 1 至 200 字的使用体验');
      return transact((state) => {
        const ticket = find(state.tickets, ticketId);
        requireThat(ticket?.customer === customer, '仅水卡本人可评价');
        const offer = purchasedCard(state, ticket);
        requireThat(offer && ticket.status === 'used', '仅已完成核销的购买水卡可评价');
        requireThat(!ticket.review, '该水卡已评价');
        ticket.review = {
          id: ticket.id,
          offerId: offer.id,
          rating: stars,
          content: text,
          createdAt: clock(),
        };
        return ticket.review;
      });
    },
    cardReviews(offerId) {
      return read()
        .tickets.map((item) => item.review)
        .filter((review) => review?.offerId === offerId)
        .sort((left, right) => right.createdAt - left.createdAt);
    },
    customerRedemptions: (customer) =>
      read().redemptions.filter((item) => item.customer === customer),
    holderCode(customer, refresh = false) {
      return transact((state) => {
        requireThat(
          state.tickets.some((item) => item.customer === customer && ticketIsOpen(item, clock())),
          '暂无可核销的水票',
        );
        const cached = state.codes[customer];
        if (!refresh && cached?.expiresAt > clock()) return cached;
        const holder = { customer, code: 'H-' + unique(), expiresAt: clock() + 10 * 60 * 1000 };
        state.codes[customer] = holder;
        return holder;
      });
    },
    issuedPaper(selectedActor) {
      admin(selectedActor);
      return read().paper;
    },
    issuedElectronic(selectedActor) {
      admin(selectedActor);
      return read().tickets.filter((item) => item.source === 'staff').map(displayWaterTitle);
    },
    issuePaper(selectedActor, input) {
      const account = admin(selectedActor);
      const outlet = lookupStore(input.storeId);
      const product = lookupProduct(input.productId);
      const count = amount(input.quantity, 500);
      const batchId = 'PB-' + unique();
      return transact((state) => {
        const tickets = Array.from({ length: count }, () => {
          state.paperSequence += 1;
          return {
            batchId,
            storeId: outlet.id,
            productId: product.id,
            serial: 'TY' + String(state.paperSequence).padStart(8, '0'),
            code: 'P-' + unique(),
            status: 'issued',
            createdAt: clock(),
            actor: account.id,
          };
        });
        state.paper.unshift(...tickets);
        return { batchId, tickets };
      });
    },
    voidPaper(selectedActor, raw) {
      admin(selectedActor);
      return transact((state) => {
        const ticket = state.paper.find((item) => item.code === redemptionCode(raw));
        requireThat(ticket?.status === 'issued', '仅尚未核销的纸票可作废');
        ticket.status = 'void';
        return ticket;
      });
    },
    issueElectronic(selectedActor, input) {
      admin(selectedActor);
      const outlet = lookupStore(input.storeId);
      const product = lookupProduct(input.productId);
      const customer = clean(input.customer);
      requireThat(customer, '请输入收票账户编号');
      const quantity = amount(input.quantity, 500);
      return transact((state) => {
        changeStock(state, outlet.id, product.id, -quantity);
        return addTicket(state, {
          storeId: outlet.id,
          productId: product.id,
          customer,
          quantity,
          source: 'staff',
          title: product.name + ' · 发放水票',
        });
      });
    },
    previewCode: (raw, selectedActor) => preview(read(), raw, selectedActor),
    redeem(raw, selectedActor, quantity, requestId = '') {
      const account = staff(selectedActor);
      const code = redemptionCode(raw);
      return transact((state) => {
        const prior =
          requestId &&
          state.redemptions.find(
            (item) => item.accountId === account.id && item.requestId === requestId,
          );
        if (prior) {
          requireThat(
            prior.code === code && prior.quantity === Number(quantity),
            '本次核销内容已变更，请重新查询',
          );
          return prior;
        }
        const match = preview(state, raw, account);
        const count = amount(quantity);
        requireThat(count <= match.max, '水票剩余数量不足');
        const entries = [];
        let rewardQuantity = 0;
        if (match.kind === 'paper') {
          match.paper.status = 'redeemed';
          match.paper.redeemedAt = clock();
          match.paper.redeemedBy = account.id;
          entries.push({ storeId: match.paper.storeId, serial: match.paper.serial, quantity: 1 });
        } else {
          let left = count;
          for (const ticket of match.scoped) {
            if (left === 0) break;
            const used = Math.min(ticket.remaining, left);
            ticket.remaining -= used;
            left -= used;
            if (ticket.source === 'purchase') rewardQuantity += used;
            if (ticket.remaining === 0) {
              ticket.status = 'used';
              if (ticket.orderId) find(state.orders, ticket.orderId).status = 'completed';
            }
            entries.push({ storeId: ticket.storeId, ticketId: ticket.id, quantity: used });
          }
        }
        const result = {
          id: 'R-' + unique(),
          kind: match.kind,
          quantity: count,
          code,
          requestId,
          accountId: account.id,
          staffName: account.name,
          customer: match.customer || '',
          entries,
          rewardQuantity,
          createdAt: clock(),
        };
        state.redemptions.unshift(result);
        return result;
      });
    },
    staffRedemptions(selectedActor) {
      const account = staff(selectedActor);
      return read().redemptions.filter(
        (item) =>
          account.role === 'admin' || item.entries.some((entry) => inScope(account, entry.storeId)),
      );
    },
    requestRefund(customer, id) {
      const updated = transact((state) => {
        const order = find(state.orders, id);
        requireThat(order?.customer === customer, '仅订单本人可申请退款');
        const ticket = ticketForOrder(state, order);
        requireThat(
          order.status === 'paid' && ticket?.remaining > 0 && ticketIsOpen(ticket, clock()),
          '当前订单没有可退的未核销水票',
        );
        ticket.status = 'refund_pending';
        order.status = 'refund_pending';
        return order;
      });
      return displayWaterTitle(updated);
    },
    pendingRefunds(selectedActor) {
      admin(selectedActor);
      return read().orders.filter((item) => item.status === 'refund_pending').map(displayWaterTitle);
    },
    decideRefund(id, selectedActor, approve) {
      admin(selectedActor);
      const updated = transact((state) => {
        const order = find(state.orders, id);
        requireThat(order?.status === 'refund_pending', '退款申请已处理或不存在');
        const ticket = ticketForOrder(state, order);
        if (approve) {
          order.refundedCents = Math.floor((order.totalCents * ticket.remaining) / ticket.quantity);
          changeStock(state, order.storeId, order.productId, ticket.remaining);
          ticket.remaining = 0;
          ticket.status = 'refunded';
          order.status = 'refunded';
        } else {
          ticket.status = 'active';
          order.status = 'paid';
        }
        return order;
      });
      return displayWaterTitle(updated);
    },
    applyMerchant(input) {
      const customer = clean(input.customer);
      const name = clean(input.name);
      const contact = clean(input.contact);
      const phone = clean(input.phone);
      const license = clean(input.license);
      const community = find(waterCommunities, input.communityId);
      requireThat(customer, '请先登录再申请');
      requireThat(name.length >= 2 && contact.length >= 2, '请填写商户名称及联系人');
      requireThat(/^1\d{10}$/.test(phone), '请输入有效的 11 位手机号码');
      requireThat(community?.cityId === input.cityId, '请选择经营城市及社区');
      requireThat(/^[A-Za-z0-9-]{8,24}$/.test(license), '请输入 8 至 24 位执照登记号');
      return transact((state) => {
        requireThat(
          !state.applications.some(
            (item) => item.customer === customer && ['pending', 'approved'].includes(item.status),
          ),
          '已有处理中或已通过的入驻申请',
        );
        const item = {
          id: 'M-' + unique(),
          customer,
          name,
          contact,
          phone,
          license,
          cityId: input.cityId,
          communityId: input.communityId,
          status: 'pending',
          note: '',
          createdAt: clock(),
        };
        state.applications.unshift(item);
        return item;
      });
    },
    merchantApplications: (customer) =>
      read().applications.filter((item) => item.customer === customer),
    merchantReviewQueue(selectedActor) {
      admin(selectedActor);
      return read().applications;
    },
    reviewMerchant(id, actor, approve, note = '') {
      admin(actor);
      return transact((state) => {
        const item = find(state.applications, id);
        requireThat(item?.status === 'pending', '入驻申请已处理或不存在');
        requireThat(approve || clean(note), '请填写驳回原因');
        item.status = approve ? 'approved' : 'rejected';
        item.note = clean(note);
        item.reviewedAt = clock();
        return item;
      });
    },
  };
}

const memory = {};
export const water = createWaterStore({
  getStorageSync: (key) => (typeof uni === 'undefined' ? memory[key] : uni.getStorageSync(key)),
  setStorageSync: (key, value) => {
    if (typeof uni === 'undefined') memory[key] = value;
    else uni.setStorageSync(key, value);
  },
});
