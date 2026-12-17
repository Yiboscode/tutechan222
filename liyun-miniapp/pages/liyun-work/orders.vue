<template>
  <s-layout :title="pages[kind][0]" :on-share-app-message="false">
    <view class="work">
      <WorkState v-if="!me" :error="error" @retry="refresh" />
      <template v-else>
        <Identity :me="me" :local="local" :job="kind" @change="refresh" />
        <template v-if="kind === 'channel'">
          <view class="block hero">
            <view class="spread"
              ><text class="muted">渠道经营</text
              ><text class="badge">{{ profile.tier_name }}</text></view
            >
            <text class="headline gap">{{ profile.valid_recruits }} 人</text
            ><text class="sub">有效招募 · {{ profile.referral_code || '暂未分配推广码' }}</text>
          </view>
          <view class="block" v-if="stats">
            <text class="strong">推广业绩</text>
            <view class="pair"
              ><text>已完成销售额</text
              ><text class="cost">{{ money(stats.completed_sales_cents) }}</text></view
            >
            <view class="pair"
              ><text>成交客户</text><text>{{ stats.buyer_count }} 人</text></view
            >
            <view class="pair"
              ><text>已完成订单</text><text>{{ stats.completed_order_count }} 单</text></view
            >
            <view class="pair"
              ><text>本月订单</text><text>{{ stats.month_order_count }} 单</text></view
            >
          </view>
          <view class="block" v-if="city">
            <text class="strong">本城市业绩</text>
            <view class="pair"
              ><text>已完成订单</text><text>{{ city.completed_order_count }} 单</text></view
            >
            <view class="pair"
              ><text>销售额</text><text>{{ money(city.revenue_cents) }}</text></view
            >
          </view>
          <view class="block">
            <view class="spread"
              ><text class="strong">直属团队</text
              ><text class="link" @tap="refresh">刷新</text></view
            >
            <text class="muted gap" v-if="!team">当前渠道等级未开放团队明细，请联系平台审核。</text>
            <text class="muted gap" v-else-if="!team.length">暂无直属团队成员</text>
            <view class="pair" v-for="entry in team" :key="entry.id">
              <text>{{ entry.name }}</text
              ><text>{{
                !entry.active ? '已停用' : entry.tier == null ? '会员' : '渠道等级 ' + entry.tier
              }}</text>
            </view>
          </view>
        </template>
        <template v-else>
          <view class="block hero">
            <text class="muted"
              >{{ kind === 'store' ? '门店交接' : '商家订单' }} ·
              {{ status === 'paid' ? '待处理' : '已发货' }}</text
            >
            <text class="headline gap">{{ total }} 单</text>
            <text class="sub">{{
              kind === 'store'
                ? '交付配送后，同城骑手即可接单。'
                : '请核对商品与物流信息，水票无需发货。'
            }}</text>
          </view>
          <view class="tabs">
            <view
              v-for="t in tabs"
              :key="t.id"
              :class="['tab', { active: status === t.id }]"
              @tap="change(t.id)"
              >{{ t.name }}</view
            >
          </view>
          <view class="spread"
            ><text class="section">订单明细</text
            ><text class="link" @tap="refresh">刷新</text></view
          >
          <view v-if="!rows.length" class="block empty"
            ><text class="muted">当前没有匹配的订单</text></view
          >
          <view v-for="row in rows" :key="row.id" class="block">
            <view class="spread"
              ><text class="mini mono grow">{{ row.number }}</text
              ><text class="badge">{{ kinds[row.kind] || '商品' }}</text></view
            >
            <view class="pair" v-for="item in row.items" :key="item.product_id">
              <view class="grow"
                ><text class="strong">{{ item.name }}</text
                ><text class="muted">{{ money(item.price_cents) }}</text></view
              ><text>× {{ item.quantity }}</text>
            </view>
            <view class="spread"
              ><view class="grow"
                ><text class="muted">{{ dateText(row.created_at * 1000, true) }}</text>
                <text class="sub" v-if="row.address"
                  >{{ row.address.name }} {{ row.address.phone_masked || row.address.phone }}</text
                >
                <text class="sub" v-if="row.address">{{ row.address.detail || '' }}</text></view
              >
              <text class="cost">{{ money(row.total_cents) }}</text></view
            >
            <text v-if="status === 'shipped'" class="muted divider">{{
              row.carrier_code === 'community'
                ? '已交接社区配送'
                : row.carrier_code + ' · ' + row.tracking_no
            }}</text>
            <template v-else-if="kind === 'merchant' && row.kind !== 'ticket'">
              <view v-if="selected === row.id" class="divider">
                <view v-if="row.store_id" class="tabs">
                  <view :class="['tab', { active: !express }]" @tap="express = false"
                    >社区配送</view
                  >
                  <view :class="['tab', { active: express }]" @tap="express = true">快递发货</view>
                </view>
                <template v-if="express">
                  <input
                    v-model="carrier"
                    class="input"
                    placeholder="快递公司代码，如 sf、ems"
                    maxlength="40"
                  />
                  <input v-model="tracking" class="input" placeholder="承运单号" maxlength="32" />
                </template>
                <view class="dock">
                  <button class="btn plain" :disabled="busy" @tap="selected = ''">取消</button>
                  <button class="btn" :disabled="busy" @tap="ship(row)">确认发货</button>
                </view>
              </view>
              <button v-else class="btn gap" :disabled="busy" @tap="select(row)"
                >填写发货信息</button
              >
            </template>
            <button
              v-else-if="kind === 'store' && (row.kind === 'water' || row.kind === 'gift')"
              class="btn gap"
              :disabled="busy"
              @tap="ship(row)"
              >交接社区配送</button
            >
            <text v-else class="muted divider">{{
              row.kind === 'ticket' ? '凭水票核销，无需发货' : '由商家发货'
            }}</text>
          </view>
          <view class="dock" v-if="page > 1 || page * 30 < total">
            <button class="btn soft" :disabled="busy || page <= 1" @tap="next(-1)">上一页</button>
            <button class="btn soft" :disabled="busy || page * 30 >= total" @tap="next(1)"
              >下一页</button
            >
          </view>
        </template>
        <WorkNav :me="me" :current="kind" :busy="busy" />
      </template>
    </view>
  </s-layout>
</template>
<script setup>
  import { ref } from 'vue';
  import { onLoad } from '@dcloudio/uni-app';
  import { pages, money, dateText } from './model.js';
  import { useWork, confirm, request, path, toast, fulfillmentPage } from './work.js';
  import WorkState from './WorkState.vue';
  import WorkNav from './WorkNav.vue';
  import Identity from './Identity.vue';
  const tabs = [
    { id: 'paid', name: '待处理' },
    { id: 'shipped', name: '已发货' },
  ];
  const kinds = { water: '订水', ticket: '水票', gift: '赠水' };
  const kind = ref('store'),
    status = ref('paid'),
    rows = ref([]),
    page = ref(1),
    total = ref(0);
  const profile = ref({}),
    team = ref(null),
    stats = ref(null),
    city = ref(null);
  const selected = ref(''),
    tracking = ref(''),
    carrier = ref(''),
    express = ref(false);
  onLoad((q) => {
    if (['store', 'merchant', 'channel'].includes(q?.kind)) kind.value = q.kind;
    if (kind.value !== 'channel' && q?.status === 'shipped') status.value = 'shipped';
  });
  const { me, busy, error, local, run, refresh } = useWork(
    () => kind.value,
    async (person) => {

      if (kind.value === 'channel') {
        const data = await request('/marketing/me');
        const can = (key) => data.permissions?.includes('marketing.' + key);
        const result = await Promise.all([
          can('self') ? request('/marketing/performance') : null,
          can('team') ? request('/marketing/team') : null,
          can('city') && can('report') && data.tier >= 3 && person.city_id
            ? request('/marketing/report?city_id=' + path(person.city_id))
            : null,
        ]);
        profile.value = data;
        stats.value = result[0];
        team.value = result[1]?.items || null;
        city.value = result[2];
      } else await load(status.value, page.value);
    },
  );
  async function load(tab, n) {
    const result = await fulfillmentPage(kind.value, tab, n);
    if (!result.items.length && n > 1) return load(tab, n - 1);
    rows.value = result.items;
    total.value = result.total;
    page.value = n;
    status.value = tab;
    selected.value = '';
  }
  function change(tab) {
    run(() => load(tab, 1));
  }
  function next(delta) {
    run(() => load(status.value, page.value + delta));
  }
  function select(row) {
    selected.value = row.id;
    tracking.value = '';
    carrier.value = '';
    express.value = !row.store_id;
  }
  function ship(row) {
    run(async () => {
      const store = kind.value === 'store',
        courier = !store && express.value;
      const payload = courier
        ? { carrier_code: carrier.value.trim().toLowerCase(), tracking_no: tracking.value.trim() }
        : { carrier_code: 'community', tracking_no: '' };
      if (
        courier &&
        (!/^[a-z0-9]{1,40}$/.test(payload.carrier_code) ||
          payload.carrier_code === 'community' ||
          !/^[A-Za-z0-9-]{6,32}$/.test(payload.tracking_no))
      )
        throw new Error('请核对快递公司代码和 6 至 32 位单号');
      if (
        !(await confirm(
          '确认发货',
          row.number +
            ' · ' +
            (courier ? payload.carrier_code + ' ' + payload.tracking_no : '交接社区配送') +
            '，确认已经发货？',
        ))
      )
        return;
      await request(
        '/' + kind.value + '/orders/' + path(row.id) + (store ? '/dispatch' : '/ship'),
        store ? {} : payload,
      );
      toast('发货成功');
      await refresh();
    });
  }
</script>
<style lang="scss">
  @import './work.scss';
</style>
