<template>
  <s-layout title="水票核销" :on-share-app-message="false">
    <view class="work">
      <WorkState v-if="!me" :error="error" @retry="refresh" />
      <template v-else>
        <Identity :me="me" :local="local" job="counter" @change="changeIdentity" />
        <WorkHero
          ticket
          :eyebrow="
            (local ? '模拟数据' : '业务后台') +
            ' · ' +
            (me.role === 'store' ? '本店核销' : '同城核销')
          "
          title="核销水票"
        >
          <!-- #ifdef H5 -->
          <text class="counter-tip">核对票面、交付桶数和适用范围</text>
          <!-- #endif -->
          <!-- #ifdef MP-WEIXIN -->
          <button class="btn scan-ticket" :disabled="busy" @tap="scan"
            ><uni-icons type="scan" size="19" color="#113d36" /> 扫一扫</button
          >
          <!-- #endif -->
        </WorkHero>
        <view v-if="pending && !local" class="block">
          <text class="strong">电子票交付待核对 · {{ pending.quantity }} 桶</text>
          <text class="muted gap">{{ dateText(pending.at, true) }} · 交付编号 {{ pending.key }}</text>
          <text class="notice">{{ uncertain }}</text>
          <text class="muted">已有对应核销记录时，请勿再次交付。无法判断时请联系管理员核对，不要换码重试。</text>
          <view class="dock">
            <button class="btn soft" :disabled="busy" @tap="refresh">刷新记录</button>
            <button class="btn" :disabled="busy || !reviewReady" @tap="resolvePending">已核对，结束此笔</button>
          </view>
        </view>
        <view class="tabs">
          <view :class="['tab', { active: kind === 'paper' }]" @tap="toggle('paper')"
            >纸质水票</view
          >
          <view :class="['tab', { active: kind === 'electronic' }]" @tap="toggle('electronic')"
            >电子水票</view
          >
        </view>
        <view class="block">
          <text class="strong">{{ kind === 'paper' ? '纸票二维码' : '客户核销码' }}</text>
          <input
            :value="text"
            class="input"
            @input="input"
            :disabled="busy"
            maxlength="512"
            placeholder="输入票码或粘贴扫码内容"
          />
          <text class="muted gap">{{
            kind === 'paper' ? '扫描核销联，纸票只可使用一次。' : '请使用客户现场出示的有效核销码。'
          }}</text>
          <view class="dock">
            <button v-if="local" class="btn soft" @tap="localCode" :disabled="busy"
              >取模拟票码</button
            >
            <!-- #ifdef H5 -->
            <button v-if="!local" class="btn soft" @tap="readPhoto" :disabled="busy">拍照或选图</button>
            <!-- #endif -->
            <button class="btn" @tap="lookup" :disabled="busy">查询水票</button>
          </view>
          <view v-if="feedback" class="notice">{{ feedback }}</view>
        </view>
        <view class="block voucher" v-if="match">
          <view class="spread"
            ><text class="strong grow">{{ match.title }}</text
            ><text class="badge">{{ match.retry ? '原交付待核对' : '可核销' }}</text></view
          >
          <text class="muted gap">{{ match.description }}</text>
          <view class="field"
            ><text>本次交付（桶）</text
            ><input v-model="quantity" type="number" maxlength="3" :disabled="busy || kind === 'paper' || !!match.retry"
          /></view>
          <button class="btn gap" :disabled="busy" @tap="redeem">{{ match.retry ? '已核对，用原编号重试' : '确认核销' }}</button>
        </view>
        <view class="block">
          <view class="spread"
            ><text class="strong">{{ local ? '本人核销记录' : '近期电子票记录' }}</text
            ><text class="link" @tap="refresh">刷新</text></view
          >
          <text class="muted gap" v-if="!records.length">暂无核销记录</text>
          <view class="pair" v-for="record in records" :key="record.id">
            <view
              ><text>{{ record.title }}</text
              ><text class="muted">{{ dateText(record.time, true) }}</text>
              <text v-if="!local" class="muted">批次 {{ record.id }}</text></view
            >
            <text class="strong">{{ record.quantity }} 桶</text>
          </view>
        </view>
        <WorkNav :me="me" current="counter" :busy="busy" />
      </template>
    </view>
  </s-layout>
</template>
<script setup>
  import { ref } from 'vue';
  import { takeTicket, sampleTicket } from '../promotion-entry.js';
  import { water, waterActors, waterProducts, waterStores } from '../../mock/water.js';
  import { createKey, dateText, scanTicket } from './model.js';
  import { useWork, request, toast, confirm, path, configured, preview } from './work.js';
  import { counterScope, redemptionJournal, uncertain } from './redemption.js';
  import WorkState from './WorkState.vue';
  import WorkHero from './WorkHero.vue';
  import WorkNav from './WorkNav.vue';
  import Identity from './Identity.vue';
  const storage = {
    get: (key) => uni.getStorageSync(key),
    set: (key, value) => uni.setStorageSync(key, value),
    remove: (key) => uni.removeStorageSync(key),
  };
  const pending = ref(null), reviewReady = ref(false);
  let scope = '';
  async function readScope(person) {
    if (preview()) throw new Error('请先连接业务后台');
    const session = await request('/auth/me');
    return counterScope(configured, person, session.user);
  }
  async function checkedJournal(person, expectedScope) {
    const current = await readScope(person);
    if (preview() || current !== expectedScope || scope !== current)
      throw new Error('核销身份或范围已变化，请刷新页面');
    return redemptionJournal(storage, current);
  }
  const text = ref(''),
    kind = ref('paper'),
    match = ref(null),
    records = ref([]),
    quantity = ref('1'),
    feedback = ref('');
  const { me, busy, error, local, run, refresh, currentSession } = useWork('counter', async (person) => {
    text.value = '';
    match.value = null;
    pending.value = null;
    reviewReady.value = false;
    const previousScope = scope;
    scope = '';
    if (local.value)
      records.value = water
        .staffRedemptions(person)
        .filter((r) => r.accountId === person.id)
        .map((r) => ({
          id: r.id,
          time: r.createdAt,
          quantity: r.quantity,
          title: r.entries[0]?.serial || '电子水票',
        }));
    else {
      scope = await readScope(person);
      if (previousScope && previousScope !== scope) feedback.value = '';
      const journal = redemptionJournal(storage, scope);
      pending.value = journal.read();
      records.value = (await request('/staff/water-tickets/records')).items.map((r) => ({
        id: r.batch_id,
        title: r.customer_name + ' · ' + r.phone_masked,
        time: r.created_at * 1000,
        quantity: r.quantity,
      }));
      reviewReady.value = !!pending.value && pending.value.key === journal.read()?.key;
    }
    const scanned = takeTicket(person);
    if (scanned && !local.value) {
      text.value = scanned.text;
      kind.value = scanned.kind;
      feedback.value = '已读入扫码内容，请先查询，核对票面和数量后再确认核销。';
    }
  });
  function resolvePending() {
    run(async (person) => {
      const row = pending.value, originalScope = scope;
      if (!row || !reviewReady.value || local.value) return;
      if (!(await confirm('已核实本次交付结果？',
        '请确认已核对 ' + row.quantity + ' 桶的核销记录及实际交付。结束后将不再保留原重试编号。此操作不撤销核销，结果不明请取消。',
        '结束此笔'))) return;
      const journal = await checkedJournal(person, originalScope);
      journal.close(row.key);
      pending.value = match.value = null;
      text.value = '';
      feedback.value = '已结束本次核对。下一次交付请重新扫码查验。';
    });
  }
  function changeIdentity() {
    feedback.value = '';
    refresh();
  }
  function input(e) {
    text.value = e.detail.value;
    match.value = null;
    feedback.value = '';
  }
  function toggle(next) {
    if (busy.value) return;
    kind.value = next;
    text.value = '';
    match.value = null;
    feedback.value = '';
  }
  function scan() {
    uni.scanCode({
      onlyFromCamera: true,
      success: (res) => {
        text.value = res.path || res.result;
        lookup();
      },
      fail: () => toast('扫码未完成，可输入票码'),
    });
  }
  // #ifdef H5
  function readPhoto() {
    if (busy.value || local.value) return;
    const originalScope = scope;
    match.value = null;
    text.value = feedback.value = '';
    uni.chooseImage({
      count: 1,
      sourceType: ['camera', 'album'],
      sizeType: ['original'],
      fail: (e) => {
        if (!String(e.errMsg).includes('cancel')) toast('无法选取图片，请输入票码');
      },
      async success(result) {
        const url = result.tempFilePaths[0];
        try {
          await run(async () => {
            if (local.value || scope !== originalScope) throw new Error('请重新查验水票');
            feedback.value = '正在本机识别二维码…';
            try {
              const { readTicketPhoto } = await import('./ticket-photo.js');
              const ticket = await readTicketPhoto(result.tempFiles[0], url);
              if (!currentSession() || scope !== originalScope) throw new Error('请重新查验水票');
              kind.value = ticket.kind;
              text.value = (ticket.kind === 'paper' ? 't=' : 'h=') + ticket.code;
              feedback.value = '已识别票码，请查询水票，核对后再确认核销。';
            } catch (e) {
              feedback.value = e.message || '识别失败，请输入票码';
            }
          });
        } finally {
          if (url?.startsWith('blob:')) URL.revokeObjectURL(url);
        }
      },
    });
  }
  // #endif
  function localCode() {
    if (!local.value) return;
    const actor = me.value;
    const store = waterStores.find((s) =>
      actor.role === 'store' ? s.id === actor.storeId : s.cityId === actor.city_id,
    );
    if (!store) return toast('当前城市尚无门店');
    const staff = waterActors[0],
      payload = { storeId: store.id, productId: waterProducts[1].id, quantity: 1 };
    try {
      if (kind.value === 'paper') {
        const ticket =
          water.issuedPaper(staff).find((t) => t.storeId === store.id && t.status === 'issued') ||
          water.issuePaper(staff, payload).tickets[0];
        text.value = 't=' + ticket.code;
      } else {
        const customer = 'mobile-ticket-' + store.id;
        if (!water.customerTickets(customer).some((t) => t.remaining > 0 && t.status === 'active'))
          water.issueElectronic(staff, { ...payload, customer, quantity: 3 });
        text.value = 'h=' + water.holderCode(customer, true).code;
      }
      lookup();
    } catch (e) {
      toast(e.message);
    }
  }
  function lookup() {
    run(async (person) => {
      feedback.value = '';
      match.value = null;
      quantity.value = '1';
      const { code, kind: type } = scanTicket(text.value, kind.value);
      if (sampleTicket(code) && !local.value) throw new Error('模拟水票不能在业务后台核销');
      kind.value = type;
      let info;
      if (local.value) {
        const result = water.previewCode(code, person);
        info = {
          title: result.title,
          max: result.max,
          description: '本次最多可核销 ' + result.max + ' 桶',
        };
        kind.value = result.kind;
      } else if (type === 'paper') {
        const result = await request('/paper-tickets/lookup?code=' + path(code));
        if (!result.can_redeem) throw new Error(result.reason || '该票不可核销');
        info = {
          title: result.ticket.product_name,
          max: 1,
          description: result.ticket.store_name + ' · ' + result.ticket.serial,
        };
      } else {
        const journal = redemptionJournal(storage, scope);
        const previous = journal.inspect(code);
        if (previous) {
          pending.value = previous;
          quantity.value = String(previous.quantity);
          // The server checks replay before ticket expiry and remaining balance.
          // Looking up a spent/expired code first would prevent recovery of its receipt.
          match.value = {
            title: '原交付编号 ' + previous.key,
            max: previous.quantity,
            description: '仅重试原交付，不可修改数量。已有记录时不需要继续操作。',
            code, retry: previous.key, scope,
          };
          return;
        }
        const result = await request('/staff/water-tickets/lookup?code=' + path(code));
        if (!result.remaining) throw new Error('当前范围内没有可核销水票');
        info = {
          title: result.customer.name + ' · ' + result.customer.phone_masked,
          max: Math.min(100, result.remaining),
          description: '可用 ' + result.remaining + ' 桶 · 单次最多 100 桶',
        };
      }
      match.value = { ...info, code, key: local.value ? createKey() : '', scope };
    });
  }
  function redeem() {
    run(async (person) => {
      const ticket = match.value,
        count = Number(quantity.value);
      if (!ticket || !Number.isInteger(count) || count < 1 || count > ticket.max)
        throw new Error('请核对核销数量');
      const prompt = ticket.retry
        ? '已核对近期核销记录及实际交付？本次只重试原来的 ' + count + ' 桶，不要再次交付。'
        : ticket.title + '，确认已交付 ' + count + ' 桶？';
      if (!(await confirm(ticket.retry ? '重试原交付' : '确认核销', prompt, ticket.retry ? '原单重试' : '核销')))
        return;
      if (ticket !== match.value || preview() !== local.value) throw new Error('请重新查验水票');
      let already = false;
      if (local.value) water.redeem(ticket.code, person, count, ticket.key);
      else if (kind.value === 'paper')
        already = (await request('/paper-tickets/redeem', { code: ticket.code })).already;
      else {
        const journal = await checkedJournal(person, ticket.scope);
        try {
          const receipt = await journal.submit({
            code: ticket.code, quantity: count, retry: ticket.retry, newKey: createKey, person, request,
          });
          feedback.value = '已确认核销 ' + count + ' 桶 · 批次 ' + receipt.batch_id;
        } catch (e) {
          match.value = null;
          pending.value = journal.read();
          reviewReady.value = false;
          feedback.value = pending.value ? uncertain : e.message;
          throw e;
        }
        pending.value = match.value = null;
        await refresh();
        return;
      }
      feedback.value = already
        ? '这张水票已由你核销，无需重复办理。'
        : '已成功核销 ' + count + ' 桶 · ' + ticket.title;
      await refresh();
    });
  }
</script>
<style lang="scss">
  @import './work.scss';
</style>
<style scoped>
  .counter-tip {
    font-size: 24rpx;
    color: #defff5;
    display: block;
    line-height: 1.55;
    margin-top: 12rpx;
  }
  .work .scan-ticket {
    border-radius: 48rpx;
    background: #ffe590;
    color: #113d36;
    margin: 16rpx 0 0;
    gap: 8rpx;
    min-height: 72rpx;
    font-size: 26rpx;
    padding: 13rpx 22rpx;
  }
  .work .tabs .tab.active {
    background: #047566;
    color: white;
  }
  .voucher {
    border: 2rpx dashed #85c6ae;
    background: linear-gradient(155deg, #e6f8fa, #fff 60%) !important;
  }
</style>
