<template>
  <s-layout title="会员中心">
    <view class="account-screen member-reference" :class="{ preview: selected !== null }">
      <view class="panel hero tier-hero" :class="'tier-' + active.id">
        <view class="spread">
          <view>
            <text class="caption">{{
              active.id === current.id ? '我的会员等级' : '预览会员等级'
            }}</text>
            <text class="page-title tier-name">{{ active.name }}</text>
            <text class="caption">{{
              active.id === current.id ? account.profile.nickname : active.minimum + ' 成长值解锁'
            }}</text>
          </view>
          <image class="tier-symbol" :src="tierImage" mode="aspectFit" />
        </view>
        <view class="tier-bottom spread">
          <text>{{ account.growth }} 成长值</text>
          <text @tap="sheet = 'growth'">成长详情 ›</text>
        </view>
        <view class="progress"
          ><view class="progress-fill" :style="{ width: progress + '%' }"
        /></view>
        <text class="caption">{{
          next
            ? '距离' + next.name + '还需 ' + (next.minimum - account.growth) + ' 成长值'
            : '已达到最高会员等级'
        }}</text>
      </view>

      <view class="panel member-status">
        <view class="member-label">
          <image
            v-if="account.profile.avatar"
            :src="account.profile.avatar"
            class="member-avatar"
            mode="aspectFill"
          />
          <view v-else class="member-avatar"
            ><uni-icons type="person-filled" color="#b0b0b0" size="21"
          /></view>
          <view>
            <text class="item-title">{{ account.profile.nickname }}</text>
            <text class="tag" @tap="showCode = true">VIP · {{ current.name }} ▣</text>
          </view>
        </view>
        <view class="member-stat" @tap="open(ACCOUNT + 'assets?tab=balance')">
          <text>{{ (account.balance / 100).toFixed(2) }}</text
          ><text>余额</text>
        </view>
        <view class="member-stat" @tap="open(ACCOUNT + 'assets?tab=points')">
          <text>{{ account.points }}</text
          ><text>积分</text>
        </view>
        <view class="member-stat" @tap="open(ACCOUNT + 'assets?tab=coupons')">
          <text>{{ account.coupons.length }}</text
          ><text>优惠券</text>
        </view>
      </view>
      <view class="panel member-offers">
        <view class="spread">
          <text class="section-title">会员福利</text>
          <text class="text-action" @tap="open(ACCOUNT + 'assets?tab=coupons')">我的券 ›</text>
        </view>
        <view v-for="offer in MEMBER_OFFERS" :key="offer.id" class="offer-row">
          <text class="offer-value">¥{{ offer.value }}</text>
          <view class="row-text">
            <text class="item-title">{{ offer.name }}</text>
            <text class="meta">{{ offer.rule }}</text>
          </view>
          <button class="button quiet" :disabled="received(offer)" @tap="claim(offer)">
            {{ received(offer) ? '已领取' : '领取' }}
          </button>
        </view>
      </view>

      <view class="panel">
        <text class="section-title">会员成长历程</text>
        <view class="levels">
          <view
            v-for="tier in MEMBER_LEVELS"
            :key="tier.id"
            class="level"
            :class="{ chosen: active.id === tier.id }"
            @tap="selected = tier.id"
          >
            <text class="number">{{ tier.minimum }}</text>
            <text class="level-name">{{ tier.name }}</text>
          </view>
        </view>
      </view>

      <view class="panel">
        <view class="spread"
          ><text class="section-title">会员权益</text
          ><text class="text-action" @tap="sheet = 'rules'">会员须知 ›</text></view
        >
        <view class="perks">
          <view v-for="perk in perks" :key="perk.title" class="perk" @tap="showPerk(perk)">
            <view class="perk-icon"><uni-icons :type="perk.icon" color="#23706b" size="22" /></view>
            <text>{{ perk.title }}</text>
          </view>
        </view>
      </view>

      <view class="panel">
        <text class="section-title">各等级权益</text>
        <view class="matrix">
          <view class="matrix-row matrix-header">
            <text>项目</text>
            <text
              v-for="tier in MEMBER_LEVELS"
              :key="tier.id"
              :class="{ highlight: tier.id === active.id }"
            >
              {{ tier.name.slice(0, 2) }}
            </text>
          </view>
          <view v-for="benefit in benefitsMatrix" :key="benefit.label" class="matrix-row">
            <text>{{ benefit.label }}</text>
            <text
              v-for="(value, index) in benefit.values"
              :key="index"
              :class="{ highlight: MEMBER_LEVELS[index].id === active.id }"
              >{{ value }}</text
            >
          </view>
        </view>
      </view>

      <view class="panel welcome-banner">
        <view class="row-text">
          <text class="section-title">福利多多</text>
          <text class="item-title">优惠多多</text>
          <button class="button quiet" @tap="showPoster = true">邀请好友</button>
        </view>
        <image class="welcome-art" :src="reference + 'membership-mascot.jpg'" mode="aspectFill" />
      </view>
      <view class="panel">
        <view class="row" @tap="open(ACCOUNT + 'assets?tab=balance')"
          ><text class="row-label row-text">余额与明细</text
          ><text class="text-action">查看 ›</text></view
        >
        <view class="row" @tap="open(ACCOUNT + 'rewards')"
          ><text class="row-label row-text">积分享兑</text
          ><text class="text-action">去兑换 ›</text></view
        >
        <view class="row" @tap="showCode = true"
          ><text class="row-label row-text">我的会员码</text
          ><text class="text-action">出示 ›</text></view
        >
        <view class="row" @tap="showPoster = true">
          <text class="row-label row-text">邀请好友</text>
          <text class="text-action">生成海报 ›</text>
        </view>
      </view>
      <AccountSheet
        :open="!!sheet"
        :title="
          sheet === 'growth' ? '成长值详情' : sheet === 'rules' ? '会员须知' : activePerk?.title
        "
        @close="sheet = ''"
      >
        <view v-if="sheet === 'growth'">
          <view class="panel growth-sheet">
            <view class="growth-gauge">
              <text class="muted">当前成长值</text>
              <text class="balance-number">{{ account.growth }}</text>
              <text class="caption">{{
                next ? '距下一级还差 ' + (next.minimum - account.growth) : '已达到最高等级'
              }}</text>
            </view>
          </view>
          <text class="section-title">成长值获取</text>
          <view class="row" @tap="openCatalog"
            ><text>购买商品增加成长值</text><text class="text-action">浏览商品 ›</text></view
          >
          <view class="row" @tap="open(ACCOUNT + 'assets?tab=balance')"
            ><text>模拟充值可增加成长值</text><text class="text-action">到余额页 ›</text></view
          >
          <view v-for="record in account.growthLedger" :key="record.id" class="row">
            <view
              ><text class="item-title">{{ record.title }}</text
              ><text class="meta">{{ formatDate(record.at) }}</text></view
            >
            <text class="text-action">+{{ record.delta }}</text>
          </view>
          <view class="actions"
            ><button class="button full quiet" @tap="sheet = 'rules'">查看成长值规则</button></view
          >
        </view>
        <view v-else-if="sheet === 'rules'" class="detail-copy">
          <text class="item-title">成长值和积分用途</text>
          <text class="meta"
            >成长值决定会员等级，积分用于兑换。消费与经确认的会员活动可获得成长值，退回订单对应的成长值按活动规则处理。</text
          >
          <text class="meta"
            >每模拟充值满 1 元，记录 1 点成长值，可用于查看等级变化。此操作不会扣款。</text
          >
        </view>
        <view v-else-if="activePerk" class="detail-copy">
          <text class="item-title">查看 {{ active.name }} 权益</text>
          <text class="meta">{{
            activePerk.icon === 'gift'
              ? '该等级积分获取倍率：' + active.multiplier + ' 倍。'
              : activePerk.description
          }}</text>
          <text class="meta">实际可用权益以商城活动页面为准。</text>
        </view>
      </AccountSheet>
      <PosterSheet
        :open="showPoster"
        heading="澧沄会员推荐"
        :code="account.profile.id"
        @close="showPoster = false"
      />
      <CodeSheet
        :open="showCode"
        title="会员码"
        :code="account.profile.id"
        @close="showCode = false"
      />
    </view>
  </s-layout>
</template>

<script setup>
  import { computed, ref } from 'vue';
  import { MEMBER_LEVELS, MEMBER_OFFERS } from '../../mock/account.js';
  import AccountSheet from './AccountSheet.vue';
  import CodeSheet from './CodeSheet.vue';
  import PosterSheet from './PosterSheet.vue';
  import { ACCOUNT, CATALOG, formatDate, open, useAccount } from './useAccount.js';

  const { account, act, store } = useAccount();
  const selected = ref(null);
  const reference = '/static/liyun/reference-account/';
  const tierImage = computed(
    () =>
      reference +
      (selected.value === null
        ? 'member-gold'
        : ['tier-silver', 'tier-silver', 'tier-diamond', 'tier-crown'][active.value.id - 1]) +
      '.jpg',
  );
  const sheet = ref('');
  const showCode = ref(false);
  const showPoster = ref(false);
  const activePerk = ref(null);
  const current = computed(() =>
    MEMBER_LEVELS.slice()
      .reverse()
      .find(({ minimum }) => account.value.growth >= minimum),
  );
  const next = computed(() => MEMBER_LEVELS.find(({ minimum }) => account.value.growth < minimum));
  const active = computed(
    () => MEMBER_LEVELS.find(({ id }) => id === selected.value) || current.value,
  );
  const progress = computed(() =>
    next.value
      ? Math.round(
          ((account.value.growth - current.value.minimum) * 100) /
            (next.value.minimum - current.value.minimum),
        )
      : 100,
  );
  const benefitsMatrix = [
    { label: '积分倍率', values: MEMBER_LEVELS.map(({ multiplier }) => '×' + multiplier) },
    { label: '会员活动', values: ['可参加', '可参加', '可参加', '可参加'] },
    { label: '生日礼遇', values: ['—', '积分礼', '加赠礼', '专享礼'] },
    { label: '专属客服', values: ['—', '—', '可使用', '可使用'] },
    { label: '优先发货', values: ['—', '—', '—', '可使用'] },
  ];
  function received(offer) {
    return account.value.coupons.some(({ offerId }) => offerId === offer.id);
  }
  function claim(offer) {
    act(() => store.claimMemberOffer(offer.id), '优惠券已领取');
  }
  const perks = [
    { title: 'N倍积分', icon: 'gift' },
    { title: '生日特权', icon: 'heart', description: '在活动开放时，可在会员中心查看生日权益。' },
    {
      title: '急速客服',
      icon: 'headphones',
      description: '有订单问题时，可在订单详情发起售后服务。',
    },
    {
      title: '优先发货',
      icon: 'paperplane',
      description: '参与活动的商品按订单页面提示安排履约。',
    },
    {
      title: '商品折扣',
      icon: 'shop',
      description: '部分商品提供会员价，具体优惠以商品页面为准。',
    },
  ];
  function openCatalog() {
    sheet.value = '';
    uni.switchTab({ url: CATALOG });
  }
  function showPerk(perk) {
    activePerk.value = perk;
    sheet.value = 'perk';
  }
</script>

<style scoped lang="scss" src="./account.scss"></style>
<style scoped>
  .matrix {
    margin-top: 18rpx;
    overflow: hidden;
    border: 1rpx solid #d6e9df;
    border-radius: 17rpx;
  }
  .matrix-row {
    display: grid;
    grid-template-columns: 1.2fr repeat(4, 1fr);
    color: #365c54;
    font-size: 22rpx;
    text-align: center;
  }
  .matrix-row + .matrix-row {
    border-top: 1rpx solid #d6e9df;
  }
  .matrix-row text {
    padding: 15rpx 2rpx;
  }
  .matrix-header,
  .matrix-row .highlight {
    background: #eaf5ee;
  }
  .matrix-row .highlight {
    color: #14564f;
    font-weight: 700;
  }
  .offer-row {
    display: flex;
    align-items: center;
    gap: 14rpx;
    margin-top: 14rpx;
    padding: 15rpx;
    border-radius: 18rpx;
    background: #eef6f3;
  }
  .offer-value {
    color: #23706b;
    font-size: 32rpx;
    font-weight: 700;
    flex-shrink: 0;
  }
  .offer-row .button {
    flex-shrink: 0;
    padding: 0 16rpx;
  }

  .tier-hero {
    min-height: 300rpx;
  }
  .tier-2 {
    background: linear-gradient(130deg, #18494a, #38866c);
  }
  .tier-3 {
    background: linear-gradient(130deg, #1c4565, #3d8d87);
  }
  .tier-4 {
    background: linear-gradient(130deg, #123345, #286278);
  }
  .tier-name {
    margin-top: 14rpx;
  }
  .tier-symbol {
    display: flex;
    align-items: center;
    justify-content: center;
    border-radius: 50%;
    width: 100rpx;
    height: 100rpx;
    border: 2rpx solid #96d3ba;
    color: #daf4e5;
    font-size: 49rpx;
  }
  .tier-bottom {
    margin-top: 24rpx;
    font-size: 24rpx;
  }
  .progress {
    height: 14rpx;
    overflow: hidden;
    margin-top: 12rpx;
    border-radius: 999rpx;
    background: #ffffff33;
  }
  .progress-fill {
    height: 100%;
    border-radius: inherit;
    min-width: 6rpx;
    background: #a8e6b5;
  }
  .levels {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 5rpx;
    margin-top: 20rpx;
  }
  .level {
    text-align: center;
    padding: 14rpx 4rpx;
    border-radius: 18rpx;
    color: #526d70;
  }
  .level.chosen {
    background: #eaf5f0;
    color: #1e6059;
  }
  .number,
  .level-name {
    display: block;
  }
  .number {
    font-size: 31rpx;
    font-weight: 750;
  }
  .level-name {
    font-size: 22rpx;
    margin-top: 6rpx;
  }
  .perks {
    display: grid;
    grid-template-columns: repeat(5, 1fr);
    gap: 6rpx;
    margin-top: 22rpx;
  }
  .perk {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 10rpx;
    text-align: center;
    font-size: 22rpx;
  }
  .perk-icon {
    display: flex;
    align-items: center;
    justify-content: center;
    border-radius: 50%;
    width: 68rpx;
    height: 68rpx;
    background: #eaf5f0;
  }
  .growth-sheet {
    background: #f4f8f6;
  }
  .detail-copy {
    padding: 14rpx 0 34rpx;
  }

  .member-reference {
    --account-green: #c15c2f;
    --account-muted: #666;
    background: #f7f7f7;
  }
  .member-reference .tier-hero {
    min-height: 375rpx;
    margin-bottom: 0;
    border-radius: 16rpx;
    color: #765929;
    background: linear-gradient(135deg, #ffa73e, #ffe5a8);
  }
  .member-reference .tier-hero .caption {
    opacity: 1;
  }
  .member-reference .tier-hero::after,
  .member-reference .tier-hero::before {
    display: none;
  }
  .member-reference .tier-symbol {
    width: 180rpx;
    height: 206rpx;
    border-radius: 0;
    border: 0;
    mix-blend-mode: multiply;
  }
  .member-reference.preview .tier-hero {
    background: linear-gradient(110deg, #d2e9f8, #7ca5c5);
    color: #243f57;
  }
  .member-reference.preview .tier-symbol {
    width: 160rpx;
    height: 150rpx;
    mix-blend-mode: normal;
  }
  .member-status {
    position: relative;
    display: flex;
    margin-top: -16rpx;
    gap: 13rpx;
    padding: 18rpx;
    border-radius: 25rpx;
    align-items: center;
    justify-content: space-between;
  }
  .member-label {
    display: flex;
    gap: 13rpx;
    align-items: center;
  }
  .member-avatar {
    display: flex;
    width: 65rpx;
    height: 65rpx;
    border-radius: 50%;
    background: #eee;
    align-items: center;
    justify-content: center;
  }
  .member-stat {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 8rpx;
    font-size: 22rpx;
  }
  .member-reference .member-offers {
    background: linear-gradient(#fff, #ffd1ad);
  }
  .member-reference .offer-row {
    background: linear-gradient(90deg, #fff, #ffd4b7 52%, #f9a770);
  }
  .member-reference .offer-value {
    color: #ed6a3b;
    font-size: 46rpx;
  }
  .member-reference .section-title {
    color: #bc5933;
  }
  .member-reference .matrix-header {
    background: #ff9b74;
  }
  .member-reference .matrix-row .highlight {
    background: #fff0df;
    color: #aa4f2b;
  }
  .welcome-banner {
    display: flex;
    align-items: center;
    border-radius: 12rpx;
    background: #7dd8d1;
  }
  .welcome-banner .section-title {
    color: #184f49;
  }
  .welcome-banner .button {
    margin-top: 16rpx;
  }
  .welcome-art {
    width: 43%;
    height: 265rpx;
  }
  .member-reference .growth-sheet {
    display: flex;
    justify-content: center;
    border: 0;
    background: #232526;
    color: #ffdfab;
    border-radius: 0;
    padding: 36rpx 0 0;
  }
  .growth-gauge {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: flex-end;
    width: 345rpx;
    height: 180rpx;
    border: 11rpx solid #b5a48c;
    border-bottom: 0;
    border-radius: 190rpx 190rpx 0 0;
    padding-bottom: 27rpx;
  }
  .growth-gauge .muted {
    color: #ffdfab;
  }
</style>
