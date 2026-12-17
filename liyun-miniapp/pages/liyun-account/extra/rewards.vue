<template>
  <s-layout title="积分享兑">
    <view class="account-screen rewards-reference">
      <view class="panel hero">
        <view class="spread"
          ><text class="caption">可用积分</text
          ><text class="hero-link" @tap="showRecords = true">兑换记录 ›</text></view
        >
        <text class="balance-number">{{ account.points }}</text>
        <text class="caption" @tap="open(ACCOUNT + 'assets?tab=points')">查看积分明细 ›</text>
      </view>

      <view class="panel row" @tap="openMembership">
        <text class="row-label row-text">会员福利及积分权益</text>
        <text class="text-action">去查看 ›</text>
      </view>
      <view class="tabs">
        <view
          v-for="item in groups"
          :key="item.id"
          class="tab"
          :class="{ active: group === item.id }"
          @tap="group = item.id"
          >{{ item.label }}</view
        >
      </view>
      <view class="reward-list" :class="{ grid: group !== 'coupon' }">
        <view
          v-for="reward in listed"
          :key="reward.id"
          class="panel reward"
          @tap="openReward(reward)"
        >
          <view class="reward-art" :class="{ 'product-art': group !== 'coupon' }">
            <view v-if="reward.value">
              <text class="voucher-value">¥{{ reward.value }}</text>
              <text class="voucher-label">优惠券</text>
            </view>
            <image
              v-else-if="reward.art"
              class="reward-image"
              :src="productImage(reward)"
              mode="aspectFill"
            />
            <view v-else class="product-size">
              <uni-icons type="circle-filled" color="#ffffff" size="30" />
              <text>{{ reward.size }}</text>
            </view>
          </view>
          <view class="reward-text">
            <text class="item-title">{{ reward.name }}</text>
            <text class="meta"
              >{{ reward.cost }} 积分<text v-if="reward.payment">
                + ¥{{ reward.payment }}</text
              ></text
            >
            <text class="text-action card-action">{{
              redeemed(reward) ? '已兑换' : canRedeem(reward) ? '查看并兑换 ›' : '查看兑换说明 ›'
            }}</text>
          </view>
        </view>
      </view>

      <AccountSheet :open="!!selected" title="兑换详情" @close="selected = null">
        <template v-if="selected">
          <image
            v-if="selected.art && photo === 0"
            class="detail-image"
            :src="productImage(selected)"
            mode="aspectFill"
          />
          <RewardArt
            v-else-if="selected.art"
            class="detail-image"
            :variant="selected.art"
            :size="selected.size"
            :still="photo === 1"
          />
          <view v-if="selected.art" class="thumbnail-list">
            <view
              v-for="(label, index) in detailScenes"
              :key="label"
              class="thumbnail"
              :class="{ chosen: photo === index }"
              @tap="photo = index"
            >
              {{ label }}
            </view>
          </view>
          <view class="selected-reward">
            <text class="item-title">{{ selected.name }}</text>
            <text class="details-cost"
              >{{ selected.cost }} 积分<text v-if="selected.payment">
                + ¥{{ selected.payment }}</text
              ></text
            >
            <view class="tabs detail-tabs">
              <view
                v-for="tab in detailTabs"
                :key="tab"
                class="tab"
                :class="{ active: detailView === tab }"
                @tap="detailView = tab"
                >{{ tab }}</view
              >
            </view>
            <view v-if="detailView === '兑换'">
              <text class="meta">{{ selected.rule }}</text>
              <text class="meta">每项可兑换一次，兑换结果保存在本机。</text>
            </view>
            <view v-else-if="detailView === '评价'"><text class="meta">暂无兑换评价</text></view>
            <view v-else>
              <text v-if="selected.size" class="meta">规格 {{ selected.size }}</text>
              <text v-if="selected.pack" class="meta">包装 {{ selected.pack }}</text>
              <text v-if="selected.value" class="meta">券面值 ¥{{ selected.value }}</text>
              <text class="meta">{{
                selected.art ? '配送范围在实际商品下单时确认。' : '兑换后请到个人资产页面查看券码。'
              }}</text>
              <view v-if="selected.art" class="long-story">
                <view v-for="section in detailStory" :key="section.src" class="detail-story">
                  <text class="item-title">{{ section.title }}</text>
                  <image :src="section.src" mode="widthFix" class="documentary" />
                </view>
                <text class="item-title">配送与服务</text>
                <text class="meta"
                  >包装破损请联系售后。配送范围、生产批次及商品信息以上线实际订单为准。</text
                >
              </view>
            </view>
          </view>
          <button class="button full" :disabled="!canRedeem(selected)" @tap="exchange">
            {{ redeemed(selected) ? '已兑换' : !canRedeem(selected) ? '可用积分不足' : '确认兑换' }}
          </button>
        </template>
      </AccountSheet>
      <AccountSheet :open="showRecords" title="兑换记录" @close="showRecords = false">
        <view v-if="!account.redemptions.length" class="empty"
          ><text class="item-title">暂无兑换记录</text></view
        >
        <view v-for="record in account.redemptions" :key="record.id" class="row">
          <view class="row-text"
            ><text class="item-title">{{ record.name }}</text
            ><text class="meta"
              >{{ formatDate(record.at) }} · {{ record.code || '已兑换' }}</text
            ></view
          >
          <text class="text-action">{{ record.cost }} 积分</text>
        </view>
      </AccountSheet>
    </view>
  </s-layout>
</template>

<script setup>
  import { computed, ref } from 'vue';
  import { REWARDS } from '../../../mock/account.js';
  import AccountSheet from '../AccountSheet.vue';
  import RewardArt from '../RewardArt.vue';
  import { ACCOUNT, confirm, formatDate, open, openMembership, useAccount } from '../useAccount.js';
  const { account, store, act } = useAccount();
  const group = ref('coupon');
  const selected = ref(null);
  const detailTabs = ['兑换', '评价', '详情'];
  const detailView = ref(detailTabs[0]);
  const photo = ref(0);
  const detailScenes = ['商品图片', '容量示意'];
  const reference = '/pages/liyun-account/extra/static/reference-account/';
  const productPictures = {
    bottle: 'water-520',
    slim: 'water-330',
    jug: 'water-4l',
    drum: 'water-125',
    barrel: 'water-15',
  };
  const detailStory = [
    { title: '森林山涧', src: reference + 'detail-forest-bottle.jpg' },
    { title: '水源环境', src: reference + 'detail-sources.jpg' },
    { title: '生产场景', src: reference + 'detail-production.jpg' },
    { title: '泡茶场景', src: reference + 'detail-tea.jpg' },
    { title: '日常饮用', src: reference + 'detail-home.jpg' },
  ];
  function productImage(reward) {
    return reference + productPictures[reward.art] + '.jpg';
  }
  function openReward(reward) {
    detailView.value = detailTabs[0];
    photo.value = 0;
    selected.value = reward;
  }
  const showRecords = ref(false);
  const groups = [
    { id: 'coupon', label: '积分兑券' },
    { id: 'free', label: '0 元换购' },
    { id: 'mixed', label: '积分加钱购' },
  ];
  const listed = computed(() => REWARDS.filter((entry) => entry.group === group.value));
  function redeemed(reward) {
    return account.value.redemptions.some(({ rewardId }) => rewardId === reward.id);
  }
  function canRedeem(reward) {
    return !redeemed(reward) && account.value.points >= reward.cost;
  }
  async function exchange() {
    const reward = selected.value;
    if (!reward || !canRedeem(reward)) return;
    const message = reward.payment
      ? '将扣减 ' + reward.cost + ' 积分并记录加价金额。本次兑换不会扣款。'
      : '将扣减 ' + reward.cost + ' 积分，兑换结果可在记录查看。';
    if (!(await confirm('确认兑换', message))) return;
    if (act(() => store.redeem(reward.id), '兑换成功')) {
      selected.value = null;
      showRecords.value = true;
    }
  }
</script>

<style scoped lang="scss" src="../account.scss"></style>
<style scoped>
  .reward-image {
    width: 100%;
    height: 187rpx;
  }
  .detail-image {
    width: 100%;
    height: 260rpx;
    border-radius: 17rpx;
  }
  .thumbnail-list {
    display: flex;
    gap: 12rpx;
    margin: 10rpx 0;
  }
  .thumbnail {
    min-width: 112rpx;
    padding: 8rpx 12rpx;
    background: #edf4ee;
    text-align: center;
    font-size: 22rpx;
    color: #1b6357;
    border: 2rpx solid transparent;
    border-radius: 9rpx;
  }
  .thumbnail.chosen {
    border-color: #23706b;
  }
  .detail-tabs {
    margin: 16rpx 0 12rpx;
  }
  .hero-link {
    font-size: 24rpx;
  }
  .reward-list.grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 15rpx;
  }
  .reward {
    display: flex;
    padding: 0;
    overflow: hidden;
    min-height: 148rpx;
  }
  .grid .reward {
    display: block;
  }
  .reward-art {
    display: flex;
    flex: 0 0 184rpx;
    align-items: center;
    justify-content: center;
    background: #dceee3;
    color: #1b6357;
    text-align: center;
    border-right: 2rpx dashed #b9d9c8;
  }
  .product-art {
    min-height: 174rpx;
    color: #ffffff;
    background: linear-gradient(160deg, #1d5d65, #3b9077);
    border: 0;
  }
  .voucher-value {
    display: block;
    font-size: 52rpx;
    font-weight: 750;
  }
  .voucher-label {
    display: block;
    font-size: 24rpx;
  }
  .product-size {
    display: grid;
    gap: 7rpx;
    justify-items: center;
    font-size: 31rpx;
    font-weight: 720;
  }
  .reward-text {
    min-width: 0;
    flex: 1;
    padding: 18rpx;
  }
  .card-action {
    display: block;
    margin-top: 8rpx;
    font-size: 23rpx;
  }
  .selected-reward {
    padding: 15rpx 0 26rpx;
  }
  .details-cost {
    display: block;
    color: #23706b;
    font-weight: 730;
    margin-top: 10rpx;
  }

  .rewards-reference {
    background: #fff;
    padding: 0 16rpx 45rpx;
    --account-green: #ef2c1d;
    --account-muted: #686868;
  }
  .rewards-reference > .tabs {
    position: sticky;
    top: 0;
    z-index: 4;
    border: 0;
    border-radius: 0;
    background: #67b9af;
  }
  .rewards-reference > .tabs .tab {
    color: #fff;
    padding: 10rpx 2rpx;
  }
  .rewards-reference > .tabs .tab.active {
    background: #ea2619;
    color: #fff;
    border-radius: 999rpx;
  }
  .rewards-reference .hero {
    min-height: 156rpx;
    border-radius: 0;
    color: #175348;
    background: linear-gradient(#fff, #bde8cc 64%, #69c9a4);
  }
  .rewards-reference .reward-list.grid {
    grid-template-columns: repeat(3, 1fr);
    gap: 12rpx;
  }
  .rewards-reference .grid .panel {
    min-width: 0;
    margin: 0;
    border-radius: 12rpx;
  }
  .rewards-reference .reward-image {
    height: 206rpx;
    display: block;
  }
  .rewards-reference .reward-text {
    padding: 12rpx 10rpx;
  }
  .rewards-reference .grid .item-title {
    font-size: 22rpx;
    overflow: hidden;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
  }
  .rewards-reference .card-action {
    font-size: 21rpx;
  }
  .rewards-reference .detail-image {
    height: 455rpx;
  }
  .rewards-reference .details-cost {
    color: #dc3322;
  }
  .documentary {
    width: 100%;
    border-radius: 6rpx;
  }
  .detail-story {
    margin: 20rpx 0;
  }
  .detail-story .item-title {
    margin-bottom: 8rpx;
  }
</style>
